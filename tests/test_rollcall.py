"""Tests for roll call parsing."""

from datetime import date
from pathlib import Path

from custom_components.eduskunta.rollcall import (
    ABSENT,
    ABSENT_DUTY,
    ABSENT_PERSONAL,
    LATE,
    PRESENT,
    RollCall,
    parse_roll_call,
    roll_call_summary,
)

PAGE = (Path(__file__).parent / "fixtures" / "roll_call.html").read_text(encoding="utf-8")


def test_parse_reasons_and_late_arrivals():
    rc = parse_roll_call("EDK-1", date(2026, 12, 16), "Nimenhuutoraportti", PAGE)
    assert rc.status("1001") == ABSENT_DUTY
    assert rc.status("1003") == ABSENT
    assert rc.status("1432") == ABSENT_PERSONAL
    assert rc.status("1002") == LATE
    assert rc.arrived["1002"] == "10.15"
    assert rc.status("9999") == PRESENT


def test_round_trip_and_summary():
    rc = parse_roll_call("EDK-1", date(2026, 12, 16), "x", PAGE)
    again = RollCall.from_dict(rc.to_dict())
    assert again == rc
    empty = RollCall("EDK-2", date(2026, 12, 15), "y")
    counts = roll_call_summary([rc, empty], "1001")
    assert counts == {"present": 1, "late": 0, "absent_duty": 1, "absent_personal": 0, "absent": 0}
