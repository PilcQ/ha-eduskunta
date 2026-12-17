"""The whole chamber: the plenary agenda, committee meetings and top speakers.

Plenary sessions publish an agenda (päiväjärjestys, "PJ 136/2026 vp") and
committee meetings an agenda (esityslista, "PeVE 136/2026 vp") with the meeting
day in ``laadintapvm`` and the time in the title ("Tiistai 12.1.2027 klo 12.00").
Both agendas share one HTML layout: each real item is a ``div.Asiakohta``
(procedural ones are ``div.MuuAsiakohta``) with the item number, its title,
the matter it concerns and the stage of handling.
"""

from __future__ import annotations

from datetime import date
import html
import re
from typing import Any
from urllib.parse import quote

from .const import DOCUMENT_URL, MATTER_URL

PLENARY = "Täysistunto"
AGENDA_TYPES = ("Esityslista", "Päiväjärjestys")
MEETING_FIELDS = [
    "edktunnus",
    "eduskuntatunnus",
    "asiakirjatyyppinimi",
    "laadintapvm",
    "nimeketeksti",
    "kielikoodi",
    "toimijaLaatija",
    "viimeisinJulkaisuajankohta",
]
ITEMS_KEPT = 8
SPEAKERS_KEPT = 10

_ITEM = re.compile(r'<div class="(Muu)?Asiakohta\b[^"]*">')
_NUMBER = re.compile(r'class="KohtaNumeroTeksti">(.*?)</span>', re.S)
_TITLE = re.compile(r'class="NimekeTeksti">(.*?)</span>', re.S)
_HEADING = re.compile(r'class="OtsikkoTeksti">(.*?)</span>', re.S)
_MATTER = re.compile(r'class="KohtaAsia">.*?class="EduskuntaTunnus"><a[^>]*>(.*?)</a>', re.S)
_STAGE = re.compile(r'class="Toimenpide">\s*<div class="ValiotsikkoTeksti">(.*?)</div>', re.S)
_NOTE = re.compile(r'class="Toimenpide">.*?<p class="edk-KappaleKooste">(.*?)</p>', re.S)
_TIME = re.compile(r"klo\s+(\d{1,2})[.:](\d{2})")
_TAGS = re.compile(r"<[^>]+>")


def _text(fragment: str | None) -> str:
    return " ".join(html.unescape(_TAGS.sub(" ", fragment or "")).split())


def _first(pattern: re.Pattern[str], block: str) -> str | None:
    match = pattern.search(block)
    return _text(match.group(1)) or None if match else None


def matter_url(matter: str | None) -> str | None:
    return MATTER_URL.format(quote(matter, safe="")) if matter else None


def parse_agenda(page: str) -> list[dict[str, Any]]:
    """The real items of an agenda page, in order."""
    starts = list(_ITEM.finditer(page or ""))
    items = []
    for index, start in enumerate(starts):
        if start.group(1):  # MuuAsiakohta: roll call, announcements, sub-headings
            continue
        end = starts[index + 1].start() if index + 1 < len(starts) else len(page)
        block = page[start.end() : end]
        matter = _first(_MATTER, block)
        items.append(
            {
                "number": (_first(_NUMBER, block) or "").rstrip(". ") or None,
                "title": _first(_TITLE, block) or _first(_HEADING, block),
                "matter": matter,
                "matter_url": matter_url(matter),
                "stage": _first(_STAGE, block),
                "note": _first(_NOTE, block),
            }
        )
    return items


def meeting_from_doc(doc: dict[str, Any]) -> dict[str, Any] | None:
    """A committee meeting or plenary session from its agenda document."""
    if doc.get("asiakirjatyyppinimi") not in AGENDA_TYPES or not doc.get("laadintapvm"):
        return None
    body = ((doc.get("toimijaLaatija") or {}).get("yhteiso") or "").strip()
    if not body:
        return None
    try:
        day = date.fromisoformat(doc["laadintapvm"][:10])
    except ValueError:
        return None
    match = _TIME.search(doc.get("nimeketeksti") or "")
    return {
        "id": doc.get("eduskuntatunnus"),
        "doc_id": doc.get("edktunnus"),
        "plenary": body == PLENARY,
        "body": body[:1].upper() + body[1:],
        "date": day.isoformat(),
        "time": f"{int(match.group(1)):02d}:{match.group(2)}" if match else None,
        "url": DOCUMENT_URL.format(doc["edktunnus"]) if doc.get("edktunnus") else None,
        "published": doc.get("viimeisinJulkaisuajankohta"),
    }


def group_code(value: str | None) -> str | None:
    """'KOK01~KANSALLISEN KOKOOMUKSEN EDUSKUNTARYHMÄ' to 'kok'."""
    code = re.sub(r"\d+$", "", (value or "").split("~", 1)[0].strip())
    return code.lower() or None


def speakers_aggregation(since: str) -> dict[str, Any]:
    """Speeches per speaker since a date (the filter must sit inside the aggregation)."""
    return {
        "unique": {
            "terms": [
                "puhuja.henkilonro",
                "puhuja.etunimi",
                "puhuja.sukunimi",
                "puhuja.eduskuntaryhma_tunnus",
            ],
            "filter": {"and": [{"property": "aloitushetki", "fromDate": since, "toDate": None}]},
        }
    }


def top_speakers(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The aggregation answer to [{member_id, name, group, count}], most speeches first."""
    speakers = []
    for row in data.get("results") or []:
        key = row.get("key") or {}
        person = key.get("puhujaHenkilonro")
        if not person:
            continue
        name = " ".join(p for p in (key.get("puhujaEtunimi"), key.get("puhujaSukunimi")) if p)
        speakers.append(
            {
                "member_id": str(person),
                "name": name or str(person),
                "group": group_code(key.get("puhujaEduskuntaryhma_tunnus")),
                "count": int(row.get("docCount") or 0),
            }
        )
    speakers.sort(key=lambda s: s["count"], reverse=True)
    return speakers[:SPEAKERS_KEPT]
