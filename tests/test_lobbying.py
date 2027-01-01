"""Tests for lobbying contacts from the Transparency Register (fictional data)."""

from __future__ import annotations

import json
from pathlib import Path

from custom_components.eduskunta.lobbying import (
    MemberLobbying,
    member_contacts,
    parse_terms,
)

FIXTURES = Path(__file__).parent / "fixtures"
TERMS = (FIXTURES / "lobbying_terms.json").read_text("utf-8")
TARGETS = (FIXTURES / "lobbying_targets.json").read_text("utf-8")
NOTIFICATIONS = (FIXTURES / "lobbying_notifications.json").read_text("utf-8")


def test_terms_skip_drafts_newest_first():
    terms = parse_terms(TERMS)
    assert [t.id for t in terms] == [5, 4]
    assert terms[0].start == "2026-01-01"
    assert terms[0].end == "2026-06-30"


def test_open_term_is_not_shown_before_it_is_published():
    """On 1 January the newest term opens for reports, still empty."""
    terms = json.loads(TERMS)
    terms[0]["status"] = "open"
    assert [t.id for t in parse_terms(terms)] == [5, 4]


def test_contacts_matched_by_name_and_title():
    term = parse_terms(TERMS)[0]
    result = member_contacts(
        term,
        TARGETS,
        NOTIFICATIONS,
        {"1": ["Maija Malli"], "2": ["Teppo Testaaja"], "3": ["Nimi Puuttuu"]},
    )
    maija = result["1"]
    # The assistant and the minister with the same name are not the member.
    assert maija.count == 3
    assert maija.organisations == [
        {"name": "Esimerkkiyhdistys ry", "count": 2},
        {"name": "Malliyhtiö Oy", "count": 1},
    ]
    assert maija.methods == {"meeting": 1, "mail": 1, "online": 1, "phone": 1}
    newest = maija.contacts[0]
    assert newest["organisation"] == "Malliyhtiö Oy"
    assert newest["methods"] == ["online", "phone"]
    assert newest["url"].endswith("/toimintailmoitus/MAL-26-0002-T")
    project = next(c for c in maija.contacts if c["project"])
    assert project["project"] == "VM1:00/2026"
    assert project["topic"] == "Hallituksen esitys esimerkkilaiksi"
    long_topic = next(c for c in maija.contacts if c["topic"].startswith("Kannanotto"))
    assert long_topic["topic"].startswith("Kannanotto kehysriiheen x")
    assert long_topic["topic"].endswith("…")
    assert len(long_topic["topic"]) == 200
    assert result["2"].count == 1
    assert result["3"].count == 0
    assert result["3"].contacts == []


def test_swedish_topic_and_round_trip():
    term = parse_terms(TERMS)[0]
    result = member_contacts(term, TARGETS, NOTIFICATIONS, {"2": ["Teppo Testaaja"]}, "sv")
    entry = result["2"]
    assert entry.contacts[0]["topic"] == "Regeringens proposition om exempellag"
    assert MemberLobbying.from_dict(entry.to_dict()) == entry
