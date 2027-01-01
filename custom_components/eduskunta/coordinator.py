"""Data update coordinator for the Eduskunta integration."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any
from urllib.parse import quote

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EduskuntaClient, EduskuntaError
from .background import SPARQL_URL, build_query, parse_wikidata
from .broadcast import (
    BROADCAST_PAGE,
    LIVE,
    RECORDING,
    broadcast_url,
    parse_broadcasts,
    parse_live_session,
    parse_stream_url,
    public,
)
from .chamber import (
    ITEMS_KEPT,
    MEETING_FIELDS,
    meeting_from_doc,
    parse_agenda,
    speakers_aggregation,
    top_speakers,
)
from .const import (
    ABSENT,
    AGENDA_INTERVAL,
    AGENDA_LOOKBACK,
    BALLOT_TEXT,
    CONF_CLOSE_MARGIN,
    CONF_MEMBERS,
    DEFAULT_CLOSE_MARGIN,
    DEFAULT_TERM_START,
    DOMAIN,
    EVENT_BROADCAST_STARTED,
    EVENT_MEMBER_INITIATIVE,
    EVENT_MEMBER_SPEAKING,
    EVENT_MEMBER_SPEECH,
    EVENT_MEMBER_VOTE,
    EVENT_NEW_VOTE,
    FUNDING_ELECTIONS,
    FUNDING_INTERVAL,
    INITIATIVE_INTERVAL,
    LATEST_COUNT,
    LIVE_SPEAKER_INTERVAL,
    LOBBYING_INTERVAL,
    LOBBYING_TERMS,
    MATTER_URL,
    MEETING_DAYS,
    PAGE_SIZE,
    PROFILE_INTERVAL,
    ROLL_CALL_COUNT,
    SPEAKER_DAYS,
    SPEAKER_INTERVAL,
    SPEECH_INTERVAL,
    STORAGE_VERSION,
    TERM_STATS_INTERVAL,
    UPDATE_INTERVAL,
    WIKIDATA_INTERVAL,
)
from .funding import (
    DECLARATIONS_FILE,
    DONORS_FILE,
    FUNDING_BASE,
    Disclosure,
    find_disclosure,
    parse_disclosures,
)
from .lobbying import (
    NOTIFICATIONS_URL,
    TARGETS_URL,
    TERMS_URL,
    MemberLobbying,
    member_contacts,
    parse_terms,
)
from .model import (
    MemberStats,
    VoteSummary,
    chamber_attendance,
    localized,
    member_stats,
    newest_first,
    summarize,
)
from .rollcall import RollCall, parse_roll_call
from .sessions import PlenarySession, SessionStatus, session_status
from .work import (
    INITIATIVE_FIELDS,
    SPEECHES_KEPT,
    initiatives_query,
    parse_initiative,
    parse_speech,
    speeches_query,
    summarize_initiatives,
)

_LOGGER = logging.getLogger(__name__)
# A term's lobbying notifications are about 9 MB and the service can be slow.
LOBBYING_TIMEOUT = aiohttp.ClientTimeout(total=180, sock_connect=10, sock_read=60)
# How soon a failed weekly download is tried again.
WEEKLY_RETRY = timedelta(hours=1)
# Profiles asked at the same time, and how long the first start waits for them.
PROFILE_REQUESTS = 5
PROFILE_WAIT = 60
# Agendas that may fail before the rest wait for the next round.
AGENDA_FAILURES = 3

type EduskuntaConfigEntry = ConfigEntry[EduskuntaCoordinator]

# Statistics window for "last 12 months" sensors.
WINDOW = timedelta(days=365)
# Pause between backfill pages, to stay well inside the API's rate limit.
BACKFILL_PAUSE = 2.0


@dataclass(slots=True)
class EduskuntaData:
    """Everything the entities need."""

    votes: list[VoteSummary] = field(default_factory=list)
    profiles: dict[str, dict[str, Any]] = field(default_factory=dict)
    term_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    term_start: date = DEFAULT_TERM_START
    backfill_done: bool = False
    stats: dict[str, MemberStats] = field(default_factory=dict)
    chamber_attendance: float | None = None
    sessions: list[PlenarySession] = field(default_factory=list)
    session: SessionStatus | None = None
    roll_calls: list[RollCall] = field(default_factory=list)
    funding: dict[str, Disclosure | None] = field(default_factory=dict)
    funding_election: int | None = None
    lobbying: dict[str, list[MemberLobbying]] = field(default_factory=dict)
    wikidata: dict[str, dict[str, Any]] = field(default_factory=dict)
    speeches: dict[str, dict[str, Any]] = field(default_factory=dict)
    meetings: list[dict[str, Any]] = field(default_factory=list)
    speakers: list[dict[str, Any]] = field(default_factory=list)
    speakers_since: str | None = None
    speakers_total: int | None = None
    initiatives: dict[str, dict[str, Any]] = field(default_factory=dict)
    broadcasts: list[dict[str, Any]] = field(default_factory=list)
    live_session: dict[str, Any] | None = None

    @property
    def latest(self) -> VoteSummary | None:
        return self.votes[0] if self.votes else None


class EduskuntaCoordinator(DataUpdateCoordinator[EduskuntaData]):
    """Poll the newest plenary votes and keep a 12-month history."""

    config_entry: EduskuntaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EduskuntaConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = EduskuntaClient(async_get_clientsession(hass))
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._votes: dict[str, VoteSummary] = {}
        self._profiles: dict[str, dict[str, Any]] = {}
        self._profiles_at: datetime | None = None
        self._term_counts: dict[str, dict[str, int]] = {}
        self._term_at: datetime | None = None
        self._term_start: date = DEFAULT_TERM_START
        self._loaded = False
        self._closed = False
        self._backfill_done = False
        # Where an interrupted history download continues: (year, first result).
        self._backfill_at: tuple[int, int] | None = None
        # Names of the background jobs running now.
        self._jobs: set[str] = set()
        # Something changed since the history was last saved.
        self._changed = False
        # Group majorities by vote id; votes don't change, so they are counted once.
        self._majorities: dict[str, dict[str, str | None]] = {}
        self._announce = False
        self._sessions: list[PlenarySession] = []
        self._agendas_at: datetime | None = None
        self._roll_calls: dict[str, RollCall] = {}
        self._funding: dict[str, Disclosure | None] = {}
        self._funding_election: int | None = None
        self._funding_at: datetime | None = None
        self._funding_tried: datetime | None = None
        self._lobbying: dict[str, list[MemberLobbying]] = {}
        self._lobbying_at: datetime | None = None
        self._wikidata: dict[str, dict[str, Any]] = {}
        self._wikidata_at: datetime | None = None
        self._speeches: dict[str, dict[str, Any]] = {}
        self._meetings: list[dict[str, Any]] = []
        self._agenda_items: dict[str, dict[str, Any]] = {}
        self._speakers: list[dict[str, Any]] = []
        self._speakers_since: str | None = None
        self._speakers_at: datetime | None = None
        self._speakers_total: int | None = None
        self._broadcasts: list[dict[str, Any]] | None = None
        self._streams: dict[str, str | None] = {}
        self._live_session: dict[str, Any] | None = None
        self._live_unsub: Any = None
        self._speeches_at: datetime | None = None
        self._initiatives: dict[str, dict[str, Any]] = {}
        self._initiatives_at: datetime | None = None

    # --- configuration -------------------------------------------------------

    @property
    def members(self) -> list[str]:
        return [str(m) for m in self.config_entry.options.get(CONF_MEMBERS, [])]

    @property
    def close_margin(self) -> int:
        return int(self.config_entry.options.get(CONF_CLOSE_MARGIN, DEFAULT_CLOSE_MARGIN))

    @property
    def ui_language(self) -> str:
        """fi, sv or en, for texts the API has in English too."""
        lang = (self.hass.config.language or "")[:2]
        return lang if lang in ("fi", "sv", "en") else "fi"

    @property
    def language(self) -> str:
        return "sv" if (self.hass.config.language or "").startswith("sv") else "fi"

    def member_name(self, person: str) -> str:
        profile = self._profiles.get(person) or {}
        first = profile.get("kutsumanimi") or profile.get("etunimet") or ""
        last = profile.get("sukunimi") or ""
        name = f"{first} {last}".strip()
        return name or self.config_entry.data.get("names", {}).get(person) or person

    # --- storage -------------------------------------------------------------

    async def _async_load(self) -> None:
        stored = await self._store.async_load() or {}
        # A year of history: turn it into objects outside the event loop.
        await self.hass.async_add_executor_job(self._restore, stored)

    def _restore(self, stored: dict[str, Any]) -> None:
        for raw in stored.get("votes", []):
            try:
                vote = VoteSummary.from_dict(raw)
            except TypeError:
                continue
            self._votes[vote.id] = vote
            self._majorities[vote.id] = vote.majority()
        self._backfill_done = bool(stored.get("backfill_done"))
        for raw in stored.get("roll_calls", []):
            try:
                roll_call = RollCall.from_dict(raw)
            except (KeyError, TypeError, ValueError):
                continue
            self._roll_calls[roll_call.doc_id] = roll_call
        funding = stored.get("funding") or {}
        try:
            self._funding = {
                p: Disclosure.from_dict(d) if d else None
                for p, d in (funding.get("members") or {}).items()
            }
            self._funding_election = funding.get("election")
            if funding.get("at"):
                self._funding_at = datetime.fromisoformat(funding["at"])
        except (KeyError, TypeError, ValueError):
            self._funding = {}
        lobbying = stored.get("lobbying") or {}
        try:
            self._lobbying = {
                p: [MemberLobbying.from_dict(t) for t in terms]
                for p, terms in (lobbying.get("members") or {}).items()
            }
            if lobbying.get("at"):
                self._lobbying_at = datetime.fromisoformat(lobbying["at"])
        except (KeyError, TypeError, ValueError):
            self._lobbying = {}
        for key in ("speeches", "initiatives", "profiles", "term_counts"):
            value = stored.get(key)
            if isinstance(value, dict):
                setattr(self, f"_{key}", value)
        wikidata = stored.get("wikidata") or {}
        if isinstance(wikidata.get("members"), dict):
            self._wikidata = wikidata["members"]
            try:
                self._wikidata_at = (
                    datetime.fromisoformat(wikidata["at"]) if wikidata.get("at") else None
                )
            except ValueError:
                self._wikidata_at = None
        if stored.get("term_start"):
            self._term_start = date.fromisoformat(stored["term_start"])
        # Announce new votes only when there is history to compare with.
        self._announce = bool(self._votes)
        self._loaded = True

    def _schedule_save(self) -> None:
        # A background task may still finish while the entry unloads. The file is several
        # megabytes, so it is written only when there is something new in it.
        if self._closed or not self._changed:
            return
        self._changed = False
        self._store.async_delay_save(self._data_to_store, 30)

    def _data_to_store(self) -> dict[str, Any]:
        return {
            "votes": [v.to_dict() for v in self._votes.values()],
            "backfill_done": self._backfill_done,
            "term_start": self._term_start.isoformat(),
            "roll_calls": [r.to_dict() for r in self._roll_calls.values()],
            "funding": {
                "election": self._funding_election,
                "at": self._funding_at.isoformat() if self._funding_at else None,
                "members": {p: d.to_dict() if d else None for p, d in self._funding.items()},
            },
            "profiles": self._profiles,
            "term_counts": self._term_counts,
            "speeches": self._speeches,
            "initiatives": self._initiatives,
            "wikidata": {
                "at": self._wikidata_at.isoformat() if self._wikidata_at else None,
                "members": self._wikidata,
            },
            "lobbying": {
                "at": self._lobbying_at.isoformat() if self._lobbying_at else None,
                "members": {p: [t.to_dict() for t in terms] for p, terms in self._lobbying.items()},
            },
        }

    async def async_shutdown(self) -> None:
        """Save the vote history right away when the entry unloads."""
        self._closed = True
        self.stop_live_polling()
        await super().async_shutdown()
        if self._loaded:
            await self._store.async_save(self._data_to_store())

    def _prune(self) -> None:
        cutoff = dt_util.now() - WINDOW
        newest = max(self._votes.values(), key=lambda v: v.start, default=None)
        for vote_id, vote in list(self._votes.items()):
            if vote is newest:
                continue
            try:
                if vote.started < cutoff:
                    del self._votes[vote_id]
            except ValueError:
                del self._votes[vote_id]
        if len(self._votes) < len(self._majorities):
            self._majorities = {k: v for k, v in self._majorities.items() if k in self._votes}
            self._changed = True

    # --- updates -------------------------------------------------------------

    async def _async_update_data(self) -> EduskuntaData:
        """Check the newest votes; everything else is fetched in the background.

        Only the votes can delay an update (and the profiles of new members the first
        start, for the device names), so a slow service never holds up the votes or the
        start of Home Assistant.
        """
        if not self._loaded:
            await self._async_load()
        new: list[VoteSummary] = []
        reachable = True
        try:
            new = await self._async_fetch_latest(dt_util.now().year)
        except (EduskuntaError, AttributeError, KeyError, TypeError, ValueError) as err:
            if not self._votes:
                raise UpdateFailed(f"Eduskunta API unavailable: {err}") from err
            _LOGGER.warning("Eduskunta API update failed, keeping old data: %s", err)
            reachable = False
        else:
            if self.data is None and (missing := self._missing(self._profiles)):
                try:
                    async with asyncio.timeout(PROFILE_WAIT):
                        await self._async_fetch_profiles(missing)
                except TimeoutError:
                    _LOGGER.debug("Profiles are slow, continuing in the background")

        self._prune()
        self._schedule_save()
        if self._announce:
            for vote in sorted(new, key=lambda v: v.start):
                self._fire_events(vote)
        self._announce = True

        self._start_job("broadcasts", self._async_fetch_broadcasts)
        # When the API is down, asking it for more would only mean more timeouts.
        if reachable:
            self._start_job("details", self._async_fetch_details)
        return self._snapshot()

    def _missing(self, known: dict[str, Any]) -> list[str]:
        """Followed members without this piece of data."""
        return [m for m in self.members if m not in known]

    def _start_job(self, name: str, job: Callable[[], Awaitable[bool]]) -> None:
        """Run a job in the background, one of each at a time; unloading cancels it.

        The job returns True when there is something new to show.
        """
        if self._closed or name in self._jobs:
            return
        self._jobs.add(name)

        async def run() -> None:
            try:
                if await job():
                    self._schedule_save()
                    self._publish()
            except Exception:
                _LOGGER.exception("Eduskunta background job %s failed", name)
            finally:
                self._jobs.discard(name)

        self.config_entry.async_create_background_task(self.hass, run(), f"{DOMAIN} {name}")

    @callback
    def _publish(self) -> None:
        """Show new data between updates.

        Not async_set_updated_data(): it restarts the update interval, and during a live
        session the changing speaker would keep postponing the next check of the votes.
        """
        if self._closed:
            return
        self.data = self._snapshot()
        self.async_update_listeners()

    async def _async_fetch_details(self) -> bool:
        """Fetch and show what is due besides the votes, one source at a time."""
        now = dt_util.now()

        def due(at: datetime | None, interval: timedelta) -> bool:
            return at is None or now - at > interval

        async def step(name: str, fetch: Awaitable[None]) -> None:
            try:
                await fetch
            except EduskuntaError as err:
                _LOGGER.debug("Eduskunta %s not available: %s", name, err)
            except Exception:
                # An unexpected answer of one source must not stop the others.
                _LOGGER.exception("Eduskunta %s could not be read", name)
            # Show each source as soon as it is there.
            self._schedule_save()
            self._publish()

        if due(self._profiles_at, PROFILE_INTERVAL):
            self._profiles_at = now
            await step("profiles", self._async_fetch_profiles(self.members))
            await step("electoral terms", self._async_fetch_term_start())
        elif missing := self._missing(self._profiles):
            await step("profiles", self._async_fetch_profiles(missing))
        if due(self._term_at, TERM_STATS_INTERVAL):
            self._term_at = now
            await step("term statistics", self._async_fetch_term_counts(self.members))
        elif missing := self._missing(self._term_counts):
            await step("term statistics", self._async_fetch_term_counts(missing))
        if due(self._agendas_at, AGENDA_INTERVAL):
            self._agendas_at = now
            await step("plenary agendas", self._async_fetch_agendas(now.date()))
            await step("roll calls", self._async_fetch_roll_calls())
            await step("meetings", self._async_fetch_meetings(now.date()))
        if due(self._speakers_at, SPEAKER_INTERVAL):
            self._speakers_at = now
            await step("speakers", self._async_fetch_speakers(now.date()))
        if due(self._speeches_at, SPEECH_INTERVAL) or self._missing(self._speeches):
            self._speeches_at = now
            await step("speeches", self._async_fetch_speeches())
        if due(self._initiatives_at, INITIATIVE_INTERVAL) or self._missing(self._initiatives):
            self._initiatives_at = now
            await step("initiatives", self._async_fetch_initiatives())
        if due(self._funding_tried, WEEKLY_RETRY) and (
            due(self._funding_at, FUNDING_INTERVAL)
            or any(m in self._profiles for m in self._missing(self._funding))
        ):
            await step("campaign funding", self._async_fetch_funding())
        if due(self._wikidata_at, WIKIDATA_INTERVAL) or (
            due(self._wikidata_at, WEEKLY_RETRY) and self._missing(self._wikidata)
        ):
            self._wikidata_at = now
            await step("Wikidata", self._async_fetch_wikidata())
        # The big downloads come last, so the other data is there first.
        if due(self._lobbying_at, LOBBYING_INTERVAL) or (
            due(self._lobbying_at, WEEKLY_RETRY)
            and any(m in self._profiles for m in self._missing(self._lobbying))
        ):
            self._lobbying_at = now
            self._start_job("lobbying", self._async_fetch_lobbying)
        if not self._backfill_done:
            self._start_job("backfill", self._async_backfill)
        return False

    def _snapshot(self) -> EduskuntaData:
        votes = newest_first(self._votes.values())
        return EduskuntaData(
            votes=votes,
            profiles=dict(self._profiles),
            term_counts=dict(self._term_counts),
            term_start=self._term_start,
            backfill_done=self._backfill_done,
            stats={p: member_stats(votes, p, self._majorities) for p in self.members},
            chamber_attendance=chamber_attendance(votes),
            sessions=list(self._sessions),
            funding={p: self._funding.get(p) for p in self.members},
            funding_election=self._funding_election,
            meetings=list(self._meetings),
            speakers=list(self._speakers),
            speakers_since=self._speakers_since,
            speakers_total=self._speakers_total,
            speeches={p: self._speeches[p] for p in self.members if p in self._speeches},
            initiatives={p: self._initiatives[p] for p in self.members if p in self._initiatives},
            broadcasts=list(self._broadcasts or []),
            live_session=self._live_session,
            wikidata={p: self._wikidata[p] for p in self.members if p in self._wikidata},
            lobbying={p: self._lobbying[p] for p in self.members if p in self._lobbying},
            roll_calls=sorted(
                self._roll_calls.values(), key=lambda r: (r.day, r.title), reverse=True
            ),
            session=session_status(self._sessions, dt_util.now()) if self._sessions else None,
        )

    async def _async_fetch_funding(self) -> None:
        """Download the campaign funding disclosures of the latest election."""
        self._funding_tried = dt_util.now()
        for year in FUNDING_ELECTIONS:
            base = FUNDING_BASE.format(year=year)
            try:
                declarations = await self.client.async_external_text(
                    base + DECLARATIONS_FILE.format(year=year)
                )
                if not declarations:
                    continue
                donors = await self.client.async_external_text(base + DONORS_FILE.format(year=year))
            except EduskuntaError as err:
                _LOGGER.debug("Campaign funding %s not available: %s", year, err)
                continue
            disclosures = await self.hass.async_add_executor_job(
                parse_disclosures, declarations, donors or ""
            )
            if not disclosures:
                continue
            funding: dict[str, Disclosure | None] = {}
            for person in self.members:
                profile = self._profiles.get(person)
                if not profile:
                    continue  # matched once the profile is loaded
                first = profile.get("kutsumanimi") or profile.get("etunimet") or ""
                last = profile.get("sukunimi") or ""
                district = (profile.get("viimeisinVaalipiiri") or {}).get("nimi") or {}
                funding[person] = find_disclosure(
                    disclosures,
                    first,
                    last,
                    district.get("fi") if isinstance(district, dict) else None,
                )
                if funding[person] is None and profile.get("etunimet"):
                    funding[person] = find_disclosure(
                        disclosures, profile["etunimet"].split()[0], last
                    )
            self._funding = funding
            self._funding_election = year
            self._funding_at = self._funding_tried
            self._changed = True
            return

    async def _async_fetch_meetings(self, today: date) -> None:
        """Plenary sessions and committee meetings of the coming days, with their items."""
        try:
            docs = await self.client.async_meeting_agendas(
                today, today + timedelta(days=MEETING_DAYS), MEETING_FIELDS
            )
        except EduskuntaError as err:
            _LOGGER.debug("Meeting agendas not available: %s", err)
            return
        meetings = []
        failures = 0
        for doc in docs:
            if doc.get("kielikoodi", "fi") != "fi":
                continue
            meeting = meeting_from_doc(doc)
            if not meeting or not meeting["doc_id"]:
                continue
            cached = self._agenda_items.get(meeting["doc_id"])
            outdated = cached is None or cached.get("published") != meeting["published"]
            if outdated and failures < AGENDA_FAILURES:
                try:
                    page = await self.client.async_document_html(meeting["doc_id"])
                except EduskuntaError as err:
                    _LOGGER.debug("Agenda %s not available: %s", meeting["id"], err)
                    failures += 1
                else:
                    items = await self.hass.async_add_executor_job(parse_agenda, page)
                    cached = {"published": meeting["published"], "items": items}
                    self._agenda_items[meeting["doc_id"]] = cached
            items = cached["items"] if cached else []
            meeting["item_count"] = len(items)
            meeting["items"] = items[: 30 if meeting["plenary"] else ITEMS_KEPT]
            meetings.append(meeting)
        meetings.sort(key=lambda m: (m["date"], m["time"] or "", not m["plenary"], m["body"]))
        keep = {m["doc_id"] for m in meetings}
        self._agenda_items = {k: v for k, v in self._agenda_items.items() if k in keep}
        self._meetings = meetings

    async def _async_fetch_speakers(self, today: date) -> None:
        """The most active speakers of the last SPEAKER_DAYS days."""
        since = (today - timedelta(days=SPEAKER_DAYS)).isoformat()
        try:
            data = await self.client.async_aggregate("puheenvuoro", speakers_aggregation(since))
        except EduskuntaError as err:
            _LOGGER.debug("Speaker statistics not available: %s", err)
            return
        self._speakers = top_speakers(data)
        self._speakers_since = since
        self._speakers_total = sum(int(r.get("docCount") or 0) for r in data.get("results") or [])

    async def _async_fetch_speeches(self) -> None:
        """Newest speeches and speech counts of each followed member."""
        lang = self.language
        year_ago = (dt_util.now() - WINDOW).date().isoformat()
        for person in self.members:
            try:
                raw = await self.client.async_search(
                    "puheenvuoro",
                    speeches_query(person),
                    "aloitushetki",
                    SPEECHES_KEPT,
                )
                term = await self.client.async_search_count(
                    "puheenvuoro", speeches_query(person, self._term_start.isoformat())
                )
                year = await self.client.async_search_count(
                    "puheenvuoro", speeches_query(person, year_ago)
                )
            except EduskuntaError as err:
                _LOGGER.debug("Speeches of %s not available: %s", person, err)
                continue
            latest = await self.hass.async_add_executor_job(_parse_speeches, raw, lang)
            old = self._speeches.get(person)
            if old is not None:
                known = {s.get("id") for s in old.get("latest") or []}
                newest_known = max(
                    (s.get("start") or "" for s in old.get("latest") or []), default=""
                )
                for speech in reversed(latest):
                    if speech["id"] not in known and (speech["start"] or "") > newest_known:
                        self.hass.bus.async_fire(
                            EVENT_MEMBER_SPEECH,
                            {"member_id": person, "member": self.member_name(person), **speech},
                        )
            result = {"term": term, "year": year, "latest": latest}
            if result != old:
                self._speeches[person] = result
                self._changed = True

    async def _async_fetch_initiatives(self) -> None:
        """Initiatives and questions this term where a followed member signed first."""
        lang = self.language
        for person in self.members:
            try:
                raw = await self.client.async_search(
                    "valtiopaivaasia",
                    initiatives_query(person, self._term_start.isoformat()),
                    "laadintapvm",
                    1000,
                    INITIATIVE_FIELDS,
                )
            except EduskuntaError as err:
                _LOGGER.debug("Initiatives of %s not available: %s", person, err)
                continue
            items, summary = await self.hass.async_add_executor_job(_parse_initiatives, raw, lang)
            old = self._initiatives.get(person)
            if old is not None:
                known = set(old.get("ids") or [])
                for item in sorted(items, key=lambda i: i.get("date") or ""):
                    if item["id"] and item["id"] not in known:
                        self.hass.bus.async_fire(
                            EVENT_MEMBER_INITIATIVE,
                            {"member_id": person, "member": self.member_name(person), **item},
                        )
            summary["ids"] = [i["id"] for i in items if i["id"]]
            if summary != old:
                self._initiatives[person] = summary
                self._changed = True

    async def _async_fetch_broadcasts(self) -> bool:
        """Live and upcoming broadcasts; fires an event when one goes live."""
        # Not announced on startup: the speech may have begun long before Home Assistant did.
        startup = self._broadcasts is None
        try:
            page = await self.client.async_external_text(BROADCAST_PAGE)
        except EduskuntaError as err:
            _LOGGER.debug("Broadcast page not available: %s", err)
            return False
        events = await self.hass.async_add_executor_job(parse_broadcasts, page or "")
        if not events:
            return False
        # Streams of live broadcasts and of the newest plenary recording (for the TV card).
        recording = next(
            (e for e in events if e["state"] == RECORDING and e["channel"] == "plenary"), None
        )
        for event in events:
            if event["state"] != LIVE and event is not recording:
                continue
            if event["id"] not in self._streams:
                try:
                    page = await self.client.async_external_text(broadcast_url(event, "fi"))
                    self._streams[event["id"]] = await self.hass.async_add_executor_job(
                        parse_stream_url, page or ""
                    )
                except EduskuntaError as err:
                    _LOGGER.debug("Stream of %s not available: %s", event["path"], err)
            event["stream_url"] = self._streams.get(event["id"])
        keep = {e["id"] for e in events if e["state"] == LIVE or e is recording}
        self._streams = {k: v for k, v in self._streams.items() if k in keep}
        if self._broadcasts is not None:
            was_live = {e["id"] for e in self._broadcasts if e["state"] == LIVE}
            for event in events:
                if event["state"] == LIVE and event["id"] not in was_live:
                    self.hass.bus.async_fire(
                        EVENT_BROADCAST_STARTED, public(event, self.ui_language)
                    )
        self._broadcasts = events
        plenary = self._live_plenary()
        if plenary is None:
            self.stop_live_polling()
            self._live_session = None
        else:
            await self._async_fetch_live_session(announce=not startup)
            # The entry may have been unloaded meanwhile; a timer started now would stay on.
            if self._live_unsub is None and not self._closed:
                self._live_unsub = async_track_time_interval(
                    self.hass,
                    self._async_live_tick,
                    LIVE_SPEAKER_INTERVAL,
                    cancel_on_shutdown=True,
                )
        return True

    def _live_plenary(self) -> dict[str, Any] | None:
        return next(
            (e for e in self._broadcasts or [] if e["state"] == LIVE and e["channel"] == "plenary"),
            None,
        )

    def stop_live_polling(self) -> None:
        if self._live_unsub is not None:
            self._live_unsub()
            self._live_unsub = None

    @callback
    def _async_live_tick(self, _now: datetime) -> None:
        self._start_job("live", self._async_update_live_session)

    async def _async_update_live_session(self) -> bool:
        before = self._live_session
        await self._async_fetch_live_session(announce=True)
        return self._live_session != before

    async def _async_fetch_live_session(self, *, announce: bool) -> None:
        """The current speaker and item of a live plenary session."""
        plenary = self._live_plenary()
        if plenary is None:
            return
        try:
            page = await self.client.async_external_text(broadcast_url(plenary, "fi"))
            session = await self.hass.async_add_executor_job(
                parse_live_session, page or "", self.ui_language
            )
        except EduskuntaError as err:
            _LOGGER.debug("Live session not available: %s", err)
            return
        if session is None:
            return
        old = (self._live_session or {}).get("speaker") or {}
        new = session.get("speaker") or {}
        if (
            announce
            and new
            and new.get("member_id") in self.members
            and (new.get("member_id"), new.get("started"))
            != (old.get("member_id"), old.get("started"))
        ):
            self.hass.bus.async_fire(
                EVENT_MEMBER_SPEAKING,
                {
                    **new,
                    "member": self.member_name(new["member_id"]),
                    "topic": (session.get("topic") or {}).get("title"),
                    "url": broadcast_url(plenary, self.ui_language),
                },
            )
        self._live_session = session

    async def _async_fetch_wikidata(self) -> None:
        """Background links (website, social accounts, Wikipedia) of followed members."""
        if not self.members:
            return
        try:
            data = await self.client.async_sparql(SPARQL_URL, build_query(self.members))
        except EduskuntaError as err:
            _LOGGER.debug("Wikidata not available: %s", err)
            return
        found = await self.hass.async_add_executor_job(parse_wikidata, data)
        # A member missing from Wikidata gets an empty entry, so it is not asked again.
        self._wikidata = {m: found.get(m, {}) for m in self.members}
        self._changed = True

    def _member_names(self) -> dict[str, list[str]]:
        names: dict[str, list[str]] = {}
        for person in self.members:
            profile = self._profiles.get(person)
            if not profile:
                continue  # matched once the profile is loaded
            last = profile.get("sukunimi") or ""
            firsts = (profile.get("etunimet") or "").split()
            options = [profile.get("kutsumanimi"), *firsts[:1], profile.get("etunimet")]
            names[person] = list(dict.fromkeys(f"{f} {last}" for f in options if f))
        return names

    async def _async_fetch_lobbying(self) -> bool:
        """Download the latest lobbying terms and keep each member's contacts."""
        names = self._member_names()
        if not names:
            return False
        try:
            raw_terms = await self.client.async_external_text(TERMS_URL) or "[]"
            terms = await self.hass.async_add_executor_job(parse_terms, raw_terms)
            result: dict[str, list[MemberLobbying]] = {p: [] for p in names}
            for term in terms[:LOBBYING_TERMS]:
                targets = await self.client.async_external_text(TARGETS_URL.format(term=term.id))
                notifications = await self.client.async_external_text(
                    NOTIFICATIONS_URL.format(term=term.id), timeout=LOBBYING_TIMEOUT
                )
                contacts = await self.hass.async_add_executor_job(
                    member_contacts,
                    term,
                    targets or "[]",
                    notifications or "[]",
                    names,
                    self.language,
                )
                for person, entry in contacts.items():
                    result[person].append(entry)
        except (EduskuntaError, ValueError, KeyError, TypeError) as err:
            _LOGGER.debug("Lobbying contacts not available: %s", err)
            return False
        self._lobbying.update(result)
        self._changed = True
        return True

    async def _async_fetch_roll_calls(self) -> None:
        """Download new roll call reports; keep the newest ROLL_CALL_COUNT."""
        try:
            docs = await self.client.async_roll_calls(ROLL_CALL_COUNT)
            for doc in docs:
                doc_id = doc.get("edktunnus")
                if not doc_id or doc_id in self._roll_calls or not doc.get("laadintapvm"):
                    continue
                page = await self.client.async_document_html(doc_id)
                if not page:
                    continue
                self._roll_calls[doc_id] = await self.hass.async_add_executor_job(
                    parse_roll_call,
                    doc_id,
                    date.fromisoformat(doc["laadintapvm"][:10]),
                    doc.get("nimeketeksti") or "",
                    page,
                )
                self._changed = True
        except (EduskuntaError, ValueError) as err:
            _LOGGER.debug("Roll calls not available: %s", err)
        newest = sorted(self._roll_calls.values(), key=lambda r: (r.day, r.title), reverse=True)
        self._roll_calls = {r.doc_id: r for r in newest[:ROLL_CALL_COUNT]}

    async def _async_fetch_agendas(self, today: date) -> None:
        try:
            docs = await self.client.async_plenary_agendas(today - AGENDA_LOOKBACK)
        except EduskuntaError as err:
            _LOGGER.debug("Plenary agendas not available: %s", err)
            return
        sessions = await self.hass.async_add_executor_job(_parse_sessions, docs)
        if sessions:
            self._sessions = sessions

    async def _async_fetch_latest(self, year: int) -> list[VoteSummary]:
        raw, total = await self.client.async_votes(year=year, count=LATEST_COUNT)
        if total < LATEST_COUNT:
            older, _ = await self.client.async_votes(year=year - 1, count=LATEST_COUNT - total)
            raw += older
        return await self._async_add(raw)

    async def _async_add(self, raw_votes: list[dict[str, Any]]) -> list[VoteSummary]:
        new = [r for r in raw_votes if r.get("id") and str(r["id"]) not in self._votes]
        if not new:
            return []
        added = []
        for vote in await self.hass.async_add_executor_job(_summarize_votes, new):
            # The backfill may have added the same vote while this page was processed.
            if not vote.start or vote.id in self._votes:
                continue
            self._votes[vote.id] = vote
            self._majorities[vote.id] = vote.majority()
            self._changed = True
            added.append(vote)
        return added

    async def _async_fetch_profiles(self, members: list[str]) -> None:
        """Profiles, a few at a time; a member whose profile fails keeps the old one."""
        slots = asyncio.Semaphore(PROFILE_REQUESTS)

        async def one(person: str) -> None:
            async with slots:
                try:
                    profile = await self.client.async_member(person)
                except EduskuntaError as err:
                    _LOGGER.debug("Profile of %s not available: %s", person, err)
                    return
            if profile and profile != self._profiles.get(person):
                self._profiles[person] = profile
                self._changed = True

        await asyncio.gather(*(one(person) for person in members))

    async def _async_fetch_term_start(self) -> None:
        if start := await self.client.async_term_start():
            self._term_start = start

    async def _async_fetch_term_counts(self, members: list[str]) -> None:
        for person in members:
            counts = await self.client.async_ballot_counts(person, self._term_start)
            if counts != self._term_counts.get(person):
                self._term_counts[person] = counts
                self._changed = True

    async def _async_backfill(self) -> bool:
        """Download the last 12 months of votes once, page by page, in the background."""
        cutoff = dt_util.now() - WINDOW
        year, start = self._backfill_at or (dt_util.now().year, 0)
        try:
            while year >= cutoff.year:
                while True:
                    self._backfill_at = (year, start)
                    raw, total = await self.client.async_votes(
                        year=year, start=start, count=PAGE_SIZE
                    )
                    added = await self._async_add(raw)
                    _LOGGER.debug("Backfill %s: %s/%s, %s new", year, start, total, len(added))
                    start += PAGE_SIZE
                    oldest = min((summarize_start(r) for r in raw), default=None)
                    if not raw or start >= total or (oldest and oldest < cutoff):
                        break
                    # Keeps the rate limit free for the normal updates; nothing waits for this.
                    await asyncio.sleep(BACKFILL_PAUSE)
                year, start = year - 1, 0
        except EduskuntaError as err:
            _LOGGER.warning("Eduskunta history download paused, continuing later: %s", err)
            return False
        self._backfill_done = True
        self._changed = True
        self._prune()
        return True

    # --- events --------------------------------------------------------------

    def _fire_events(self, vote: VoteSummary) -> None:
        if vote.cancelled:
            return
        lang = self.language
        base = {
            "vote_id": vote.id,
            "title": localized(vote.title, lang),
            "item": localized(vote.item, lang),
            "matter": localized(vote.matter, lang),
            "start": vote.start,
        }
        self.hass.bus.async_fire(
            EVENT_NEW_VOTE,
            {
                **base,
                "result": vote.result,
                "yes": vote.yes,
                "no": vote.no,
                "blank": vote.blank,
                "absent": vote.absent,
                "margin": vote.margin,
                "close": vote.margin < self.close_margin,
                "passed": vote.passed,
            },
        )
        majority = vote.majority()
        texts = BALLOT_TEXT.get(self.ui_language, BALLOT_TEXT["en"])
        matter = vote.matter.get("fi")
        result = {
            "result": vote.result,
            "passed": vote.passed,
            "matter_url": MATTER_URL.format(quote(matter, safe="")) if matter else None,
        }
        for person in self.members:
            ballot = vote.ballots.get(person)
            if ballot is None:
                continue
            group = vote.groups.get(person)
            self.hass.bus.async_fire(
                EVENT_MEMBER_VOTE,
                {
                    **base,
                    "member_id": person,
                    "member": self.member_name(person),
                    "ballot": ballot,
                    "present": ballot != ABSENT,
                    "group": group,
                    "group_majority": majority.get(group) if group else None,
                    "deviated": vote.deviated(person, majority) or False,
                    "ballot_text": texts.get(ballot, ballot),
                    "group_majority_text": texts.get(majority.get(group)) if group else None,
                    **result,
                },
            )


def _summarize_votes(raw_votes: list[dict[str, Any]]) -> list[VoteSummary]:
    votes = []
    for raw in raw_votes:
        try:
            votes.append(summarize(raw))
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            # One malformed vote must not stop the others.
            _LOGGER.debug("Vote %s skipped: %r", raw.get("id"), err)
    return votes


def _parse_speeches(raw: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    return [parse_speech(r, lang) for r in raw]


def _parse_initiatives(
    raw: list[dict[str, Any]], lang: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    items = [parse_initiative(r, lang) for r in raw]
    return items, summarize_initiatives(items)


def _parse_sessions(docs: list[dict[str, Any]]) -> list[PlenarySession]:
    return [s for doc in docs if (s := PlenarySession.from_api(doc))]


def summarize_start(raw: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(raw.get("aanestysalkuaika") or "")
    except ValueError:
        return None
