"""Client for the Eduskunta open data API (https://api.eduskunta.fi)."""

from __future__ import annotations

import asyncio
from datetime import date
import json
import logging
from typing import Any

import aiohttp

from .const import API_BALLOT, API_BASE, BALLOTS

_LOGGER = logging.getLogger(__name__)

# A server that does not answer is given up quickly; a slow download may still finish.
TIMEOUT = aiohttp.ClientTimeout(total=60, sock_connect=10, sock_read=30)


class EduskuntaError(Exception):
    """The API could not be reached or answered with an error."""


def _decode_text(raw: bytes) -> str:
    """Text of a response; some open data files are still cp1252."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _load_json(raw: bytes) -> Any:
    return json.loads(raw)


def _reason(err: Exception) -> str:
    """Text of an error; a timeout has none of its own."""
    return str(err) or type(err).__name__


class EduskuntaClient:
    """Small async wrapper around the endpoints the integration uses."""

    def __init__(self, session: aiohttp.ClientSession, base: str = API_BASE) -> None:
        self._session = session
        self._base = base.rstrip("/")

    async def _request(
        self, method: str, path: str, body: dict | None = None, *, text: bool = False
    ) -> Any:
        url = f"{self._base}/{path.lstrip('/')}"
        last: Exception | None = None
        # One retry, at once: a dropped connection often works again. A timeout or a rate
        # limit would only be made worse, so those wait for the next update.
        for _ in range(2):
            try:
                async with self._session.request(
                    method, url, json=body, timeout=TIMEOUT, headers={"Accept": "application/json"}
                ) as resp:
                    if resp.status == 404:
                        return None
                    if resp.status == 429:
                        last = EduskuntaError(f"{method} {path}: HTTP 429")
                        break
                    if resp.status >= 500:
                        raise EduskuntaError(f"{method} {path}: HTTP {resp.status}")
                    if resp.status >= 400:
                        error_body = await asyncio.to_thread(_decode_text, await resp.read())
                        raise EduskuntaError(
                            f"{method} {path}: HTTP {resp.status} {error_body[:200]}"
                        )
                    if text:
                        return await asyncio.to_thread(_decode_text, await resp.read())
                    return await asyncio.to_thread(_load_json, await resp.read())
            except (aiohttp.ClientError, TimeoutError, ValueError, EduskuntaError) as err:
                last = err
                _LOGGER.debug("%s %s failed: %s", method, path, _reason(err))
                if isinstance(err, TimeoutError):
                    break
        raise EduskuntaError(_reason(last)) from last

    async def async_active_members(self) -> list[dict[str, str]]:
        """Current members of parliament: [{"id", "first_name", "last_name"}], sorted by name."""
        data = await self._request("GET", "reference-data/kansanedustajat") or []
        members = [
            {
                "id": str(row["tunnus"]),
                "first_name": (row.get("nimi") or "").strip(),
                "last_name": (row.get("sukunimi") or "").strip(),
            }
            for row in data
            if row.get("aktiivinen") and row.get("tunnus")
        ]
        members.sort(key=lambda m: (m["last_name"].lower(), m["first_name"].lower()))
        return members

    async def async_member(self, person: str) -> dict[str, Any] | None:
        """Profile of one member by henkilönumero."""
        return await self._request("GET", f"kansanedustajat/{person}")

    async def async_term_start(self) -> date | None:
        """Start date of the current electoral term."""
        data = await self._request("GET", "reference-data/vaalikaudet") or []
        current = [r for r in data if r.get("alkupvm") and not r.get("loppupvm")]
        if not current:
            return None
        return max(date.fromisoformat(r["alkupvm"][:10]) for r in current)

    async def async_votes(
        self, *, year: int, start: int = 0, count: int = 25
    ) -> tuple[list[dict[str, Any]], int]:
        """Plenary votes of one parliamentary year, newest first. Returns (votes, total)."""
        expression = {"and": [{"property": "istuntovpvuosi", "match": str(year)}]}
        body = {
            "category": "aanestys",
            "combinedSearch": False,
            "maxResults": count,
            "startFromIndex": start,
            "expression": expression,
            "sort": [{"property": "aanestysalkuaika", "ascending": False}],
        }
        data = await self._request("POST", "search", body) or {}
        total = int((data.get("searchMetadata") or {}).get("totalResultCount") or 0)
        votes = [r["aanestys"] for r in data.get("results") or [] if r.get("aanestys")]
        return votes, total

    async def async_plenary_agendas(self, since: date) -> list[dict[str, Any]]:
        """Agendas (päiväjärjestys) of plenary sessions since a date, oldest first.

        An agenda is published the day before its session, so the newest one
        tells when Parliament sits next.
        """
        body = {
            "category": "asiakirja",
            "combinedSearch": False,
            "maxResults": 300,
            "expression": {
                "and": [
                    {"property": "asiakirjatyyppinimi", "match": "Päiväjärjestys"},
                    {"property": "laadintapvm", "fromDate": since.isoformat(), "toDate": None},
                ]
            },
            "sort": [{"property": "laadintapvm", "ascending": True}],
        }
        data = await self._request("POST", "search", body) or {}
        return [r["asiakirja"] for r in data.get("results") or [] if r.get("asiakirja")]

    async def async_roll_calls(self, count: int) -> list[dict[str, Any]]:
        """Newest roll call reports (nimenhuutoraportti), newest first."""
        body = {
            "category": "asiakirja",
            "combinedSearch": False,
            "maxResults": count,
            "expression": {
                "and": [{"property": "asiakirjatyyppinimi", "match": "Nimenhuutoraportti"}]
            },
            "sort": [{"property": "laadintapvm", "ascending": False}],
        }
        data = await self._request("POST", "search", body) or {}
        return [
            r["asiakirja"]
            for r in data.get("results") or []
            if (r.get("asiakirja") or {}).get("asiakirjatyyppinimi") == "Nimenhuutoraportti"
            and r["asiakirja"].get("kielikoodi", "fi") == "fi"
        ]

    async def async_search(
        self,
        category: str,
        expression: dict[str, Any],
        sort: str,
        count: int,
        fields: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Search one category, newest first; returns the inner objects."""
        body: dict[str, Any] = {
            "category": category,
            "combinedSearch": False,
            "maxResults": count,
            "startFromIndex": 0,
            "expression": expression,
            "sort": [{"property": sort, "ascending": False}],
        }
        if fields:
            body["fields"] = {"operation": "include", "list": fields}
        data = await self._request("POST", "search", body) or {}
        return [r[category] for r in data.get("results") or [] if r.get(category)]

    async def async_aggregate(self, category: str, agg: dict[str, Any]) -> dict[str, Any]:
        return (
            await self._request(
                "POST", "aggregations/unique-by", {"category": category, "agg": agg}
            )
            or {}
        )

    async def async_meeting_agendas(
        self, since: date, until: date, fields: list[str]
    ) -> list[dict[str, Any]]:
        """Agendas of plenary sessions and committee meetings between two days."""
        body = {
            "category": "asiakirja",
            "combinedSearch": False,
            "maxResults": 300,
            "fields": {"operation": "include", "list": fields},
            "expression": {
                "and": [
                    {
                        "or": [
                            {"property": "asiakirjatyyppinimi", "match": "Esityslista"},
                            {"property": "asiakirjatyyppinimi", "match": "Päiväjärjestys"},
                        ]
                    },
                    {
                        "property": "laadintapvm",
                        "fromDate": since.isoformat(),
                        "toDate": until.isoformat(),
                    },
                ]
            },
            "sort": [{"property": "laadintapvm", "ascending": True}],
        }
        data = await self._request("POST", "search", body) or {}
        return [r["asiakirja"] for r in data.get("results") or [] if r.get("asiakirja")]

    async def async_search_count(self, category: str, expression: dict[str, Any]) -> int:
        data = await self._request(
            "POST", "search/count", {"category": category, "expression": expression}
        )
        return int((data or {}).get("count") or 0)

    async def async_document_html(self, doc_id: str) -> str:
        """A document as HTML, by its EDK id."""
        return await self._request("GET", f"asiakirjat/edktunnus/{doc_id}/html", text=True) or ""

    async def async_external_text(
        self, url: str, timeout: aiohttp.ClientTimeout = TIMEOUT
    ) -> str | None:
        """A text file from another open data service; None if it does not exist."""
        try:
            async with self._session.get(url, timeout=timeout) as resp:
                if resp.status == 404:
                    return None
                if resp.status >= 400:
                    raise EduskuntaError(f"GET {url}: HTTP {resp.status}")
                raw = await resp.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EduskuntaError(f"GET {url}: {_reason(err)}") from err
        return await asyncio.to_thread(_decode_text, raw)

    async def async_sparql(self, url: str, query: str) -> dict[str, Any]:
        """Run a SPARQL query (Wikidata asks clients to name themselves)."""
        headers = {
            "Accept": "application/sparql-results+json",
            "User-Agent": "HomeAssistant-Eduskunta (https://github.com/PilcQ/ha-eduskunta)",
        }
        try:
            async with self._session.get(
                url, params={"query": query, "format": "json"}, headers=headers, timeout=TIMEOUT
            ) as resp:
                if resp.status >= 400:
                    raise EduskuntaError(f"SPARQL: HTTP {resp.status}")
                return await asyncio.to_thread(_load_json, await resp.read())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise EduskuntaError(f"SPARQL: {_reason(err)}") from err

    async def async_count(self, expression: dict[str, Any]) -> int:
        data = await self._request(
            "POST", "search/count", {"category": "aanestys", "expression": expression}
        )
        return int((data or {}).get("count") or 0)

    async def async_ballot_counts(self, person: str, since: date) -> dict[str, int]:
        """How a member voted since a date: {"yes": n, "no": n, "blank": n, "absent": n}."""
        when = {"property": "aanestysalkuaika", "fromDate": since.isoformat(), "toDate": None}

        async def one(ballot: str) -> int:
            return await self.async_count(
                {
                    "and": [
                        when,
                        {
                            "property": "aanestystapahtumat",
                            "with": {
                                "and": [
                                    {"property": "henkilonumero", "match": person},
                                    {"property": "kayttaytyminen.fi", "match": API_BALLOT[ballot]},
                                ]
                            },
                        },
                    ]
                }
            )

        counts = await asyncio.gather(*(one(b) for b in BALLOTS))
        return dict(zip(BALLOTS, counts, strict=True))
