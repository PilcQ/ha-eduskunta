"""Pure data handling: turn API votes into compact summaries and compute statistics."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .const import ABSENT, BLANK, NO, YES

_BALLOT_BY_TEXT = {
    "jaa": YES,
    "ja": YES,
    "ei": NO,
    "nej": NO,
    "tyhjää": BLANK,
    "tyhjä": BLANK,
    "blank": BLANK,
    "poissa": ABSENT,
    "frånvarande": ABSENT,
}


def parse_ballot(value: Any) -> str | None:
    """Normalise a ballot from the API ({"fi": "Jaa", ...} or plain text)."""
    if isinstance(value, dict):
        value = value.get("fi") or value.get("sv")
    if not isinstance(value, str):
        return None
    return _BALLOT_BY_TEXT.get(value.strip().lower())


def _lang(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {k: v for k, v in value.items() if k in ("fi", "sv", "en") and v}
    if isinstance(value, str) and value:
        return {"fi": value}
    return {}


def localized(value: dict[str, str] | None, language: str) -> str | None:
    """Pick a language from a {"fi": ..., "sv": ...} dict, falling back to Finnish."""
    if not value:
        return None
    return value.get(language) or value.get("fi") or next(iter(value.values()), None)


@dataclass(slots=True)
class VoteSummary:
    """One plenary vote, reduced to what the integration needs (~3 kB)."""

    id: str
    start: str
    session_id: str
    title: dict[str, str] = field(default_factory=dict)
    item: dict[str, str] = field(default_factory=dict)
    stage: dict[str, str] = field(default_factory=dict)
    matter: dict[str, str] = field(default_factory=dict)
    agenda: dict[str, str] = field(default_factory=dict)
    yes: int = 0
    no: int = 0
    blank: int = 0
    absent: int = 0
    total: int = 0
    cancelled: bool = False
    # henkilonumero -> ballot
    ballots: dict[str, str] = field(default_factory=dict)
    # henkilonumero -> parliamentary group abbreviation (Finnish)
    groups: dict[str, str] = field(default_factory=dict)
    # group abbreviation -> {"fi": name, "sv": name}
    group_names: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def started(self) -> datetime:
        return datetime.fromisoformat(self.start)

    @property
    def margin(self) -> int:
        return abs(self.yes - self.no)

    @property
    def result(self) -> str:
        return f"{self.yes}–{self.no}"

    @property
    def passed(self) -> bool:
        """True when the Yes side won. What Yes means is in the vote title."""
        return self.yes > self.no

    def majority(self) -> dict[str, str | None]:
        """Each group's majority ballot among members who voted, or None on a tie.

        Groups with fewer than two members present have no meaningful majority.
        """
        tallies: dict[str, Counter[str]] = {}
        for person, ballot in self.ballots.items():
            if ballot == ABSENT:
                continue
            group = self.groups.get(person)
            if group:
                tallies.setdefault(group, Counter())[ballot] += 1
        result: dict[str, str | None] = {}
        for group, counts in tallies.items():
            ranked = counts.most_common(2)
            if sum(counts.values()) < 2 or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
                result[group] = None
            else:
                result[group] = ranked[0][0]
        return result

    def deviated(self, person: str, majority: dict[str, str | None] | None = None) -> bool | None:
        """True if the member voted against their group's majority.

        None when the member was absent, not in this vote, or the group had no majority.
        """
        ballot = self.ballots.get(person)
        if ballot is None or ballot == ABSENT:
            return None
        group = self.groups.get(person)
        majority = self.majority() if majority is None else majority
        expected = majority.get(group) if group else None
        if expected is None:
            return None
        return ballot != expected

    def to_dict(self) -> dict[str, Any]:
        # Not asdict(): its deep copy of a year of votes would block the event loop.
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VoteSummary:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


def summarize(raw: dict[str, Any]) -> VoteSummary:
    """Build a summary from one vote object of the API."""
    kohta = raw.get("kohta") or {}
    docs = kohta.get("asiakirjat") or {}
    tulos = raw.get("aanestystulos") or {}
    summary = VoteSummary(
        id=str(raw["id"]),
        start=raw.get("aanestysalkuaika") or raw.get("istuntoalkuaika") or "",
        session_id=str(raw.get("istunnonTunniste") or ""),
        title=_lang(raw.get("aanestysotsikko")),
        item=_lang(kohta.get("otsikko")),
        stage=_lang(kohta.get("kasittelyotsikkonimi")),
        matter=_lang(docs.get("paaasiakirjaEduskuntatunnus")),
        agenda=_lang(raw.get("paivajarjestyksenotsikko")),
        yes=int(tulos.get("jaa") or 0),
        no=int(tulos.get("ei") or 0),
        blank=int(tulos.get("tyhjia") or 0),
        absent=int(tulos.get("poissa") or 0),
        total=int(tulos.get("yhteensa") or 0),
        cancelled=bool(raw.get("aanestysmitatoity")),
    )
    for event in raw.get("aanestystapahtumat") or []:
        person = str(event.get("henkilonumero") or "")
        ballot = parse_ballot(event.get("kayttaytyminen"))
        if not person or ballot is None:
            continue
        summary.ballots[person] = ballot
        abbr = (event.get("edkryhmalyhenne") or {}).get("fi")
        if abbr:
            abbr = abbr.strip()
            summary.groups[person] = abbr
            if abbr not in summary.group_names:
                summary.group_names[abbr] = _lang(event.get("eduskuntaryhma"))
    if not summary.total and summary.ballots:
        counts = Counter(summary.ballots.values())
        summary.yes, summary.no = counts[YES], counts[NO]
        summary.blank, summary.absent = counts[BLANK], counts[ABSENT]
        summary.total = len(summary.ballots)
    return summary


def newest_first(votes: Iterable[VoteSummary]) -> list[VoteSummary]:
    """Valid (not cancelled) votes, newest first."""
    return sorted((v for v in votes if not v.cancelled), key=lambda v: v.start, reverse=True)


@dataclass(slots=True)
class MemberStats:
    """Statistics for one member over a set of votes."""

    votes: int = 0
    yes: int = 0
    no: int = 0
    blank: int = 0
    absent: int = 0
    comparable: int = 0
    deviations: int = 0
    last_deviation: str | None = None

    @property
    def present(self) -> int:
        return self.votes - self.absent

    @property
    def attendance(self) -> float | None:
        return round(100 * self.present / self.votes, 1) if self.votes else None

    @property
    def deviation_rate(self) -> float | None:
        return round(100 * self.deviations / self.comparable, 1) if self.comparable else None

    def share(self, ballot: str) -> float | None:
        return round(100 * getattr(self, ballot) / self.votes, 1) if self.votes else None


def member_stats(
    votes: Iterable[VoteSummary],
    person: str,
    majorities: dict[str, dict[str, str | None]] | None = None,
) -> MemberStats:
    """Count a member's ballots and party-line deviations. Votes newest first.

    `majorities` maps vote id to that vote's group majorities, to avoid recomputing them.
    """
    stats = MemberStats()
    for vote in votes:
        ballot = vote.ballots.get(person)
        if ballot is None:
            continue
        stats.votes += 1
        setattr(stats, ballot, getattr(stats, ballot) + 1)
        majority = majorities.get(vote.id) if majorities is not None else None
        deviated = vote.deviated(person, majority)
        if deviated is None:
            continue
        stats.comparable += 1
        if deviated:
            stats.deviations += 1
            if stats.last_deviation is None:
                stats.last_deviation = vote.id
    return stats


def chamber_attendance(votes: Iterable[VoteSummary]) -> float | None:
    """Average share of members present across votes, in percent."""
    seats = present = 0
    for vote in votes:
        if not vote.total:
            continue
        seats += vote.total
        present += vote.total - vote.absent
    return round(100 * present / seats, 1) if seats else None
