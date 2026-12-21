"""Tests for the plenary session calendar."""

from datetime import date, datetime

from custom_components.eduskunta.sessions import (
    AUTUMN,
    CHRISTMAS,
    EASTER,
    ELECTION,
    OTHER,
    SUMMER,
    PlenarySession,
    easter,
    election_day,
    session_status,
)


def s(day: str) -> PlenarySession:
    return PlenarySession(
        day=date.fromisoformat(day), agenda=f"PJ {day}", title="", hour=14, minute=0
    )


def at(day: str, hour: int = 12) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:00:00")


def test_from_api_reads_plenary_agendas_only():
    doc = {
        "eduskuntatunnus": "PJ 135/2026 vp",
        "laadintapvm": "2026-12-17",
        "nimeketeksti": "Torstai 17.12.2026 klo 10.00",
        "edktunnus": "EDK-2026-AK-78392",
    }
    session = PlenarySession.from_api(doc)
    assert session.day == date(2026, 12, 17)
    assert (session.hour, session.minute) == (10, 0)
    assert PlenarySession.from_api({**doc, "eduskuntatunnus": "SuVE 67/2026 vp"}) is None


def test_sitting_today_is_not_a_break():
    status = session_status([s("2026-12-16"), s("2026-12-17")], at("2026-12-17"))
    assert status.sitting_today
    assert not status.on_break


def test_christmas_break_starts_after_last_december_session():
    status = session_status([s("2026-12-16"), s("2026-12-17")], at("2026-12-18"))
    assert status.on_break
    assert status.break_type == CHRISTMAS
    assert status.break_start == date(2026, 12, 18)
    assert status.next_day == date(2027, 2, 2)  # first Tuesday of February
    assert status.next_estimated
    assert status.break_end == date(2027, 2, 1)
    assert status.days_left == 46


def test_weekend_is_not_a_break():
    status = session_status([s("2026-11-26"), s("2026-11-27")], at("2026-11-28"))
    assert not status.on_break


def test_known_autumn_break():
    status = session_status([s("2026-10-23"), s("2026-11-03")], at("2026-10-26"))
    assert status.on_break
    assert status.break_type == AUTUMN
    assert status.break_end == date(2026, 11, 2)
    assert not status.next_estimated
    assert status.next_session.day == date(2026, 11, 3)


def test_easter_break():
    assert easter(2026) == date(2026, 4, 5)
    status = session_status([s("2026-03-27"), s("2026-04-07")], at("2026-04-01"))
    assert status.break_type == EASTER


def test_summer_break_estimates_september():
    status = session_status([s("2026-06-23"), s("2026-07-21")], at("2026-08-01"))
    assert status.on_break
    assert status.break_type == SUMMER
    assert status.next_day == date(2026, 9, 1)
    assert status.next_estimated


def test_unannounced_gap_has_no_end():
    status = session_status([s("2026-05-15")], at("2026-05-21"))
    assert status.on_break
    assert status.break_type == OTHER
    assert status.break_end is None
    assert status.days_left is None


def test_election_day():
    assert election_day(2027) == date(2027, 4, 18)
    assert election_day(2023) == date(2023, 4, 2)
    assert election_day(2031) == date(2031, 4, 20)
    assert election_day(2026) is None


def test_election_break_before_parliamentary_election():
    status = session_status([s("2027-03-11"), s("2027-04-28")], at("2027-03-20"))
    assert status.on_break
    assert status.break_type == ELECTION  # Easter 28.3.2027 falls inside it
    assert status.election_day == date(2027, 4, 18)
    assert status.break_end == date(2027, 4, 27)


def test_unannounced_election_break():
    status = session_status([s("2027-03-12")], at("2027-03-20"))
    assert status.break_type == ELECTION
    assert status.break_end is None


def test_winter_break_in_election_year_stays_winter():
    status = session_status([s("2027-02-19"), s("2027-03-02")], at("2027-02-24"))
    assert status.break_type != ELECTION
    assert status.election_day is None
