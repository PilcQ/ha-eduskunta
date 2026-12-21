"""Sensors for the Eduskunta integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import quote

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .background import background
from .const import BALLOTS, DOCUMENT_URL, MATTER_URL, MEETING_DAYS, MEMBER_URL, PHOTO_URL
from .coordinator import EduskuntaConfigEntry, EduskuntaCoordinator, EduskuntaData
from .entity import EduskuntaEntity
from .funding import REPORT_URL
from .interests import parse_interests
from .lobbying import SOURCE_URL as LOBBYING_URL
from .model import MemberStats, VoteSummary, localized
from .rollcall import ROLL_CALL_STATES, roll_call_summary

# Read-only entities backed by one coordinator.
PARALLEL_UPDATES = 0

VOTE_API_URL = "https://api.eduskunta.fi/api/v1/taysistunnot/aanestykset/{}"


def matter_url(vote: VoteSummary) -> str | None:
    """Link to the matter's page on eduskunta.fi, e.g. HE 280/2026 vp."""
    matter = vote.matter.get("fi")
    return MATTER_URL.format(quote(matter, safe="")) if matter else None


def vote_attributes(coordinator: EduskuntaCoordinator, vote: VoteSummary) -> dict[str, Any]:
    """Common attributes describing one vote."""
    lang = coordinator.language
    matter = localized(vote.matter, lang)
    return {
        "vote_id": vote.id,
        "title": localized(vote.title, lang),
        "item": localized(vote.item, lang),
        "stage": localized(vote.stage, lang),
        "matter": matter,
        "matter_url": matter_url(vote),
        "start": vote.start,
        "session": vote.session_id,
        "api_url": VOTE_API_URL.format(vote.id),
    }


def session_attributes(d: EduskuntaData) -> dict[str, Any]:
    """Session calendar attributes shared by the break and next session entities."""
    status = d.session
    if status is None:
        return {}
    last, nxt = status.last_session, status.next_session
    return {
        "sitting_today": status.sitting_today,
        "break_type": status.break_type,
        "break_start": status.break_start.isoformat() if status.break_start else None,
        "break_end": status.break_end.isoformat() if status.break_end else None,
        "days_left": status.days_left,
        "election_day": status.election_day.isoformat() if status.election_day else None,
        "last_session": last.day.isoformat() if last else None,
        "next_session": status.next_day.isoformat() if status.next_day else None,
        "next_session_estimated": status.next_estimated,
        "next_session_time": (
            f"{nxt.hour:02d}:{nxt.minute:02d}" if nxt and nxt.hour is not None else None
        ),
        "agenda": nxt.agenda if nxt else None,
        "agenda_url": DOCUMENT_URL.format(nxt.doc_id) if nxt and nxt.doc_id else None,
    }


@dataclass(frozen=True, kw_only=True)
class EduskuntaSensorDescription(SensorEntityDescription):
    """Describes an Eduskunta sensor. `person` is None for chamber sensors."""

    value_fn: Callable[[EduskuntaCoordinator, EduskuntaData, str | None], Any]
    # Show the member's official portrait as the entity picture.
    photo: bool = False
    # Long lists kept out of the recorder database.
    detailed: bool = False
    attrs_fn: Callable[[EduskuntaCoordinator, EduskuntaData, str | None], dict[str, Any]] | None = (
        None
    )


# --- chamber -----------------------------------------------------------------


def _latest_result(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> str | None:
    return d.latest.result if d.latest else None


def _latest_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    vote = d.latest
    if vote is None:
        return {}
    lang = c.language
    majority = vote.majority()
    return {
        **vote_attributes(c, vote),
        "yes": vote.yes,
        "no": vote.no,
        "blank": vote.blank,
        "absent": vote.absent,
        "total": vote.total,
        "margin": vote.margin,
        "passed": vote.passed,
        "groups": {
            abbr: {
                "name": localized(vote.group_names.get(abbr), lang),
                "majority": ballot,
            }
            for abbr, ballot in sorted(majority.items())
        },
        "recent": [
            {
                "vote_id": v.id,
                "title": localized(v.item, lang),
                "matter": localized(v.matter, lang),
                "matter_url": matter_url(v),
                "result": v.result,
                "start": v.start,
            }
            for v in d.votes[1:6]
        ],
    }


def _latest_time(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> datetime | None:
    return d.latest.started if d.latest else None


def _chamber_attendance(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> float | None:
    return d.chamber_attendance


def _chamber_attendance_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, _: str | None
) -> dict[str, Any]:
    return {"votes": len(d.votes), "history_complete": d.backfill_done}


def _next_session(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> date | None:
    return d.session.next_day if d.session else None


def _next_session_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    return session_attributes(d)


def _today() -> str:
    return dt_util.now().date().isoformat()


def _next_plenary(d: EduskuntaData) -> dict[str, Any] | None:
    today = _today()
    return next((m for m in d.meetings if m["plenary"] and m["date"] >= today), None)


def _agenda(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> int | None:
    meeting = _next_plenary(d)
    return meeting["item_count"] if meeting else None


def _agenda_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    meeting = _next_plenary(d)
    if not meeting:
        return {}
    return {
        "agenda": meeting["id"],
        "date": meeting["date"],
        "time": meeting["time"],
        "url": meeting["url"],
        "items": meeting["items"],
    }


def _followed_committees(c: EduskuntaCoordinator, d: EduskuntaData) -> dict[str, list[str]]:
    """Committee name (lower case) -> names of followed members sitting on it."""
    result: dict[str, list[str]] = {}
    for person in c.members:
        profile = d.profiles.get(person) or {}
        for row in _current(profile.get("valiokuntajasenyydet")):
            name = (localized(row.get("valiokuntaNimi"), "fi") or "").lower()
            if name:
                result.setdefault(name, []).append(c.member_name(person))
    return result


def _upcoming_committees(d: EduskuntaData) -> list[dict[str, Any]]:
    today = _today()
    return [m for m in d.meetings if not m["plenary"] and m["date"] >= today]


def _committee_meetings(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> int:
    return len(_upcoming_committees(d))


def _committee_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    followed = _followed_committees(c, d)
    meetings = [
        {**m, "followed_members": followed.get(m["body"].lower(), [])}
        for m in _upcoming_committees(d)
    ]
    return {
        "days_ahead": MEETING_DAYS,
        "meetings": [
            {k: v for k, v in m.items() if k not in ("doc_id", "plenary", "published")}
            for m in meetings[:40]
        ],
    }


def _speakers(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> int | None:
    return d.speakers_total


def _speakers_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    if d.speakers_since is None:
        return {}
    followed = set(c.members)
    return {
        "since": d.speakers_since,
        "speakers": [{**s, "followed": s["member_id"] in followed} for s in d.speakers],
    }


CHAMBER_SENSORS: tuple[EduskuntaSensorDescription, ...] = (
    EduskuntaSensorDescription(
        key="latest_vote",
        value_fn=_latest_result,
        attrs_fn=_latest_attrs,
    ),
    EduskuntaSensorDescription(
        key="latest_vote_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_latest_time,
    ),
    EduskuntaSensorDescription(
        key="chamber_attendance",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_chamber_attendance,
        attrs_fn=_chamber_attendance_attrs,
    ),
    EduskuntaSensorDescription(
        key="next_session",
        device_class=SensorDeviceClass.DATE,
        value_fn=_next_session,
        attrs_fn=_next_session_attrs,
    ),
    EduskuntaSensorDescription(
        key="plenary_agenda",
        detailed=True,
        value_fn=_agenda,
        attrs_fn=_agenda_attrs,
    ),
    EduskuntaSensorDescription(
        key="committee_meetings",
        detailed=True,
        value_fn=_committee_meetings,
        attrs_fn=_committee_attrs,
    ),
    EduskuntaSensorDescription(
        key="top_speakers",
        detailed=True,
        value_fn=_speakers,
        attrs_fn=_speakers_attrs,
    ),
)


# --- members -----------------------------------------------------------------


def _ballot(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> str | None:
    for vote in d.votes:
        if person in vote.ballots:
            return vote.ballots[person]
    return None


def _ballot_attrs(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> dict[str, Any]:
    for vote in d.votes:
        if person in vote.ballots:
            majority = vote.majority()
            group = vote.groups.get(person)
            return {
                **vote_attributes(c, vote),
                "result": vote.result,
                "group": group,
                "group_majority": majority.get(group) if group else None,
                "deviated": vote.deviated(person, majority),
            }
    return {}


def _stats(d: EduskuntaData, person: str | None) -> MemberStats:
    return d.stats.get(person or "") or MemberStats()


def _attendance(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> float | None:
    return _stats(d, person).attendance


def _attendance_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    stats = _stats(d, person)
    return {
        "votes": stats.votes,
        "present": stats.present,
        "absent": stats.absent,
        "chamber_average": d.chamber_attendance,
        "history_complete": d.backfill_done,
    }


def _term_counts(d: EduskuntaData, person: str | None) -> dict[str, int]:
    return d.term_counts.get(person or "", {})


def _term_attendance(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> float | None:
    counts = _term_counts(d, person)
    total = sum(counts.values())
    return round(100 * (total - counts.get("absent", 0)) / total, 1) if total else None


def _term_attrs(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> dict[str, Any]:
    counts = _term_counts(d, person)
    total = sum(counts.values())
    attrs: dict[str, Any] = {"votes": total, "term_start": d.term_start.isoformat()}
    for ballot in BALLOTS:
        attrs[ballot] = counts.get(ballot, 0)
        attrs[f"{ballot}_share"] = round(100 * counts.get(ballot, 0) / total, 1) if total else None
    return attrs


def _deviation(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> float | None:
    return _stats(d, person).deviation_rate


def _deviation_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    stats = _stats(d, person)
    attrs: dict[str, Any] = {
        "deviations": stats.deviations,
        "comparable_votes": stats.comparable,
        "history_complete": d.backfill_done,
    }
    for ballot in BALLOTS:
        attrs[f"{ballot}_share"] = stats.share(ballot)
    if stats.last_deviation:
        vote = next(v for v in d.votes if v.id == stats.last_deviation)
        attrs["last_deviation"] = {
            **vote_attributes(c, vote),
            "ballot": vote.ballots.get(person or ""),
        }
    return attrs


def _group(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> str | None:
    profile = d.profiles.get(person or "") or {}
    group = (profile.get("viimeisinEduskuntaryhma") or {}).get("nimi")
    return localized(group, c.language) if isinstance(group, dict) else group


def _current(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows or [] if isinstance(r, dict) and not r.get("loppupvm")]


def _profile_attrs(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> dict[str, Any]:
    profile = d.profiles.get(person or "") or {}
    lang = c.language
    district = (profile.get("viimeisinVaalipiiri") or {}).get("nimi")
    minister = profile.get("nykyinenMinisteriys") or {}
    committees = [
        {
            "name": localized(r.get("valiokuntaNimi"), lang),
            "role": localized(r.get("rooli"), lang),
            "since": r.get("alkupvm"),
        }
        for r in _current(profile.get("valiokuntajasenyydet"))
    ]
    return {
        "member_id": person,
        "first_name": profile.get("kutsumanimi") or profile.get("etunimet"),
        "last_name": profile.get("sukunimi"),
        "electoral_district": localized(district, lang) if isinstance(district, dict) else None,
        "committees": committees,
        "minister": localized(minister, lang) if isinstance(minister, dict) else None,
        "profession": localized(profile.get("ammatti"), lang),
        "home_municipality": profile.get("kotikunta"),
        "birth_year": profile.get("syntymavuosi"),
        "email": profile.get("sahkoposti"),
        "phone": profile.get("puhelinnumero"),
        "member_since": min(
            (r.get("alkupvm") for r in profile.get("edustajatoimet") or [] if r.get("alkupvm")),
            default=None,
        ),
        "status": profile.get("edustajantoimenTila"),
        "profile_url": MEMBER_URL.format(person),
        "photo_url": PHOTO_URL.format(person),
    }


def _roll_call(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> str | None:
    return d.roll_calls[0].status(person) if d.roll_calls and person else None


def _roll_call_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    if not d.roll_calls or person is None:
        return {}
    latest = d.roll_calls[0]
    counts = roll_call_summary(d.roll_calls, person)
    away = counts["absent_duty"] + counts["absent_personal"] + counts["absent"]
    return {
        "date": latest.day.isoformat(),
        "session": latest.title,
        "arrived": latest.arrived.get(person),
        "report_url": DOCUMENT_URL.format(latest.doc_id),
        "roll_calls": len(d.roll_calls),
        "since": d.roll_calls[-1].day.isoformat(),
        **{f"count_{state}": n for state, n in counts.items()},
        "away_share": round(100 * away / len(d.roll_calls), 1),
        "last_absence": next(
            (
                {"date": r.day.isoformat(), "reason": r.absent[person]}
                for r in d.roll_calls
                if person in r.absent and person not in r.arrived
            ),
            None,
        ),
    }


def _interests(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> int | None:
    profile = d.profiles.get(person or "")
    return parse_interests(profile, c.language)["count"] if profile else None


def _interests_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    profile = d.profiles.get(person or "")
    if not profile:
        return {}
    data = parse_interests(profile, c.language)
    return {
        "year": data["year"],
        "interests": data["interests"],
        "income": data["income"],
        "gifts": data["gifts"],
        "gift_count": len(data["gifts"]),
        "source_url": MEMBER_URL.format(person),
    }


def _funding(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> float | None:
    disclosure = d.funding.get(person or "")
    return disclosure.totals.get("total_costs") if disclosure else None


def _funding_attrs(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> dict[str, Any]:
    disclosure = d.funding.get(person or "")
    if disclosure is None:
        return {"election": d.funding_election, "declared": False}
    return {
        "election": d.funding_election,
        "declared": True,
        **disclosure.totals,
        "support_group": disclosure.support_group or None,
        "submitted": disclosure.submitted,
        "donors": disclosure.donors,
        "donor_count": len(disclosure.donors),
        "source_url": REPORT_URL.format(year=d.funding_election),
    }


def _background(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> int | None:
    profile = d.profiles.get(person or "")
    if not profile:
        return None
    return background(profile, d.wikidata.get(person or ""), c.ui_language, dt_util.now().date())[
        "age"
    ]


def _background_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    profile = d.profiles.get(person or "")
    if not profile:
        return {}
    data = background(profile, d.wikidata.get(person or ""), c.ui_language, dt_util.now().date())
    data.pop("age")
    data["profile_url"] = MEMBER_URL.format(person)
    return data


def _speeches(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> int | None:
    data = d.speeches.get(person or "")
    return data.get("term") if data else None


def _speeches_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    data = d.speeches.get(person or "")
    if not data:
        return {}
    latest = data.get("latest") or []
    return {
        "term_start": d.term_start.isoformat(),
        "last_12_months": data.get("year"),
        "last_speech": latest[0]["start"] if latest else None,
        "speeches": latest,
    }


def _initiatives(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> int | None:
    data = d.initiatives.get(person or "")
    return data.get("total") if data else None


def _initiatives_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    data = d.initiatives.get(person or "")
    if not data:
        return {}
    return {
        "term_start": d.term_start.isoformat(),
        **(data.get("counts") or {}),
        "answered_questions": data.get("answered_questions"),
        "pending": data.get("pending"),
        "latest": data.get("latest") or [],
    }


def _lobbying(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> int | None:
    terms = d.lobbying.get(person or "")
    return terms[0].count if terms else None


def _lobbying_attrs(
    c: EduskuntaCoordinator, d: EduskuntaData, person: str | None
) -> dict[str, Any]:
    terms = d.lobbying.get(person or "")
    if not terms:
        return {}
    latest = terms[0]
    return {
        "term_start": latest.term_start,
        "term_end": latest.term_end,
        "organisation_count": len(latest.organisations),
        "methods": latest.methods,
        "organisations": latest.organisations[:15],
        "contacts": latest.contacts,
        "previous_terms": [
            {"term_start": t.term_start, "term_end": t.term_end, "count": t.count}
            for t in terms[1:]
        ],
        "source_url": LOBBYING_URL,
    }


MEMBER_SENSORS: tuple[EduskuntaSensorDescription, ...] = (
    EduskuntaSensorDescription(
        key="latest_ballot",
        device_class=SensorDeviceClass.ENUM,
        options=list(BALLOTS),
        value_fn=_ballot,
        attrs_fn=_ballot_attrs,
    ),
    EduskuntaSensorDescription(
        key="roll_call",
        device_class=SensorDeviceClass.ENUM,
        options=list(ROLL_CALL_STATES),
        value_fn=_roll_call,
        attrs_fn=_roll_call_attrs,
    ),
    EduskuntaSensorDescription(
        key="attendance_12m",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_attendance,
        attrs_fn=_attendance_attrs,
    ),
    EduskuntaSensorDescription(
        key="attendance_term",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_term_attendance,
        attrs_fn=_term_attrs,
    ),
    EduskuntaSensorDescription(
        key="party_line_deviation",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_deviation,
        attrs_fn=_deviation_attrs,
    ),
    EduskuntaSensorDescription(
        key="declared_interests",
        state_class=SensorStateClass.MEASUREMENT,
        detailed=True,
        value_fn=_interests,
        attrs_fn=_interests_attrs,
    ),
    EduskuntaSensorDescription(
        key="campaign_funding",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        suggested_display_precision=0,
        detailed=True,
        value_fn=_funding,
        attrs_fn=_funding_attrs,
    ),
    EduskuntaSensorDescription(
        key="speeches",
        state_class=SensorStateClass.TOTAL,
        detailed=True,
        value_fn=_speeches,
        attrs_fn=_speeches_attrs,
    ),
    EduskuntaSensorDescription(
        key="initiatives",
        state_class=SensorStateClass.TOTAL,
        detailed=True,
        value_fn=_initiatives,
        attrs_fn=_initiatives_attrs,
    ),
    EduskuntaSensorDescription(
        key="background",
        native_unit_of_measurement=UnitOfTime.YEARS,
        detailed=True,
        value_fn=_background,
        attrs_fn=_background_attrs,
    ),
    EduskuntaSensorDescription(
        key="lobbying_contacts",
        state_class=SensorStateClass.MEASUREMENT,
        detailed=True,
        value_fn=_lobbying,
        attrs_fn=_lobbying_attrs,
    ),
    EduskuntaSensorDescription(
        key="parliamentary_group",
        entity_category=EntityCategory.DIAGNOSTIC,
        photo=True,
        value_fn=_group,
        attrs_fn=_profile_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EduskuntaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[EduskuntaSensor] = [
        (EduskuntaDetailSensor if description.detailed else EduskuntaSensor)(
            coordinator, description, None
        )
        for description in CHAMBER_SENSORS
    ]
    for person in coordinator.members:
        entities += [
            (EduskuntaDetailSensor if d.detailed else EduskuntaSensor)(coordinator, d, person)
            for d in MEMBER_SENSORS
        ]
    async_add_entities(entities)


class EduskuntaSensor(EduskuntaEntity, SensorEntity):
    """A chamber or member sensor."""

    entity_description: EduskuntaSensorDescription

    def __init__(
        self,
        coordinator: EduskuntaCoordinator,
        description: EduskuntaSensorDescription,
        person: str | None,
    ) -> None:
        super().__init__(coordinator, description.key, person)
        self.entity_description = description
        if description.photo and person:
            self._attr_entity_picture = PHOTO_URL.format(person)

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(
            self.coordinator, self.coordinator.data, self.person
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(
            self.coordinator, self.coordinator.data, self.person
        )


class EduskuntaDetailSensor(EduskuntaSensor):
    """A sensor with long lists in its attributes, which are not recorded."""

    _unrecorded_attributes = frozenset(
        {
            "interests",
            "income",
            "gifts",
            "donors",
            "support_group",
            "source_url",
            "organisations",
            "contacts",
            "methods",
            "previous_terms",
            "education",
            "career",
            "social",
            "speeches",
            "latest",
            "items",
            "meetings",
            "speakers",
        }
    )
