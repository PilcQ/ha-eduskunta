"""Plenary session calendar: is Parliament sitting or on a break?

The API has no session calendar, but every plenary session gets an agenda
(päiväjärjestys, "PJ 135/2026 vp") the day before. From the agendas we know
the last session held and, once published, the next one. A gap of more than
a week between sessions is a break. When the next agenda is not out yet, the
break's end is estimated from Parliament's yearly rhythm (2023-2026):

* Christmas break: last session mid-December, the spring session opens on
  the first Tuesday of February.
* Summer break: last session in June or July, plenary sessions resume on
  the first Tuesday of September.
* Shorter breaks (autumn holiday week 44, Easter) end when the next agenda
  is published.
* Election break: in a parliamentary election year Parliament stops sitting
  a few weeks before election day (normally the third Sunday of April,
  Election Act 714/1998 s. 2) and the new Parliament meets after it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Any

# Longest normal gap between two sessions (Thursday -> Tuesday is 5 days).
NORMAL_GAP = 7
# Days without a session and without a published next agenda that mean a break.
UNANNOUNCED_GAP = 5

CHRISTMAS = "christmas"
SUMMER = "summer"
AUTUMN = "autumn"
EASTER = "easter"
WINTER = "winter"
ELECTION = "election"
OTHER = "other"
BREAK_TYPES = (CHRISTMAS, SUMMER, AUTUMN, EASTER, WINTER, ELECTION, OTHER)

# Parliamentary election days that differ from the rule (third Sunday of April).
ELECTION_DAYS = {2019: date(2019, 4, 14), 2023: date(2023, 4, 2)}
# A break that starts this many days before election day is the election break.
ELECTION_LEAD = 60

_TIME = re.compile(r"klo\s+(\d{1,2})[.:](\d{2})")


@dataclass(frozen=True, slots=True)
class PlenarySession:
    """One plenary session from its agenda."""

    day: date
    agenda: str
    title: str
    doc_id: str | None = None
    hour: int | None = None
    minute: int | None = None

    @classmethod
    def from_api(cls, doc: dict[str, Any]) -> PlenarySession | None:
        tunnus = doc.get("eduskuntatunnus") or ""
        if not tunnus.startswith("PJ ") or not doc.get("laadintapvm"):
            return None
        try:
            day = date.fromisoformat(doc["laadintapvm"][:10])
        except ValueError:
            return None
        title = doc.get("nimeketeksti") or ""
        match = _TIME.search(title)
        return cls(
            day=day,
            agenda=tunnus,
            title=title,
            doc_id=doc.get("edktunnus"),
            hour=int(match.group(1)) if match else None,
            minute=int(match.group(2)) if match else None,
        )


@dataclass(frozen=True, slots=True)
class SessionStatus:
    """Whether Parliament is sitting, and the break it is on."""

    on_break: bool
    sitting_today: bool
    last_session: PlenarySession | None
    next_session: PlenarySession | None
    next_day: date | None
    next_estimated: bool
    break_type: str | None = None
    break_start: date | None = None
    break_end: date | None = None
    days_left: int | None = None
    election_day: date | None = None


def election_day(year: int) -> date | None:
    """Parliamentary election day of `year`, or None if there is no election.

    Elections are held every four years (2023, 2027, ...) on the third Sunday
    of April. A snap election would show as an ordinary break.
    """
    if year % 4 != 3:
        return None
    if year in ELECTION_DAYS:
        return ELECTION_DAYS[year]
    first = date(year, 4, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 14)


def easter(year: int) -> date:
    """Easter Sunday (Gregorian, anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return date(year, month, day + 1)


def first_tuesday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(1 - first.weekday()) % 7)


def expected_next(last: date) -> date | None:
    """Estimated next session after a long seasonal break, or None if unknown."""
    if last.month == 12:
        return first_tuesday(last.year + 1, 2)
    if last.month == 1:
        return first_tuesday(last.year, 2)
    if last.month in (6, 7, 8):
        return first_tuesday(last.year, 9)
    return None


def break_type(start: date, end: date | None) -> str:
    """Name a break by its season."""
    vote = election_day(start.year)
    if (
        vote
        and vote - timedelta(days=ELECTION_LEAD) <= start <= vote
        and (end is None or end >= vote - timedelta(days=7))
    ):
        return ELECTION
    if start.month in (12, 1):
        return CHRISTMAS
    if start.month in (6, 7, 8):
        return SUMMER
    sunday = easter(start.year)
    until = end or start + timedelta(days=14)
    if start <= sunday + timedelta(days=1) and until >= sunday - timedelta(days=3):
        return EASTER
    if start.month in (10, 11):
        return AUTUMN
    if start.month in (2, 3):
        return WINTER
    return OTHER


def session_status(sessions: list[PlenarySession], now: datetime) -> SessionStatus:
    """Work out the session status at `now` (local time)."""
    today = now.date()
    by_day: dict[date, PlenarySession] = {}
    for session in sorted(sessions, key=lambda s: (s.day, s.hour or 0, s.minute or 0)):
        by_day.setdefault(session.day, session)
    days = sorted(by_day)
    past = [d for d in days if d <= today]
    future = [d for d in days if d > today]
    last = by_day[past[-1]] if past else None
    known_next = by_day[future[0]] if future else None
    sitting_today = today in by_day

    next_day = known_next.day if known_next else None
    estimated = False
    on_break = False
    if last and not sitting_today:
        if known_next:
            on_break = (known_next.day - last.day).days > NORMAL_GAP
        else:
            gap = (today - last.day).days
            christmas = last.day.month == 12 and last.day.day >= 17
            on_break = gap >= UNANNOUNCED_GAP or christmas
            if on_break and (guess := expected_next(last.day)) and guess > today:
                next_day, estimated = guess, True

    if not on_break or last is None:
        return SessionStatus(
            on_break=False,
            sitting_today=sitting_today,
            last_session=last,
            next_session=known_next,
            next_day=next_day,
            next_estimated=estimated,
        )

    start = last.day + timedelta(days=1)
    end = next_day - timedelta(days=1) if next_day else None
    kind = break_type(start, end)
    return SessionStatus(
        on_break=True,
        sitting_today=False,
        last_session=last,
        next_session=known_next,
        next_day=next_day,
        next_estimated=estimated,
        break_type=kind,
        break_start=start,
        break_end=end,
        days_left=(end - today).days + 1 if end else None,
        election_day=election_day(start.year) if kind == ELECTION else None,
    )
