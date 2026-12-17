"""Tests for speeches, initiatives and questions (fictional texts)."""

from __future__ import annotations

import json
from pathlib import Path

from custom_components.eduskunta.work import (
    initiatives_query,
    parse_initiative,
    parse_speech,
    speeches_query,
    summarize_initiatives,
)

DATA = json.loads((Path(__file__).parent / "fixtures" / "work.json").read_text("utf-8"))


def test_queries():
    assert speeches_query("1432") == {"and": [{"property": "puhuja.henkilonro", "match": "1432"}]}
    assert speeches_query("1432", "2023-04-05")["and"][1]["fromDate"] == "2023-04-05"
    signer = initiatives_query("1432", "2023-04-05")["and"][0]
    assert signer["property"] == "ensimmainenAllekirjoittaja.fi"
    assert signer["with"]["and"][0] == {"property": "henkilonro", "match": "1432"}


def test_parse_speech():
    speech = parse_speech(DATA["speeches"][0], "fi")
    assert speech["id"] == "PUH 133/2026/3.2/1/1"
    assert speech["type"] == "Vastauspuheenvuoro"
    assert speech["matter"] == "HE 280/2026 vp"
    assert speech["matter_url"].endswith("HE%20280%2F2026%20vp")
    assert speech["minutes"] == "PTK 133/2026 vp"
    assert len(speech["excerpt"]) <= 240
    assert speech["excerpt"].endswith("…")
    swedish = parse_speech(DATA["speeches"][0], "sv")
    assert swedish["title"] == "Regeringens proposition om exempellag"
    assert swedish["minutes"] == "PTK 133/2026 vp"  # no Swedish minutes in the fixture


def test_initiatives_summary():
    items = [parse_initiative(r, "fi") for r in DATA["initiatives"]]
    assert items[0]["url"].endswith("KK%20500%2F2026%20vp")
    assert items[0]["cosigners"] == 3
    assert items[2]["cosigners"] == 0
    summary = summarize_initiatives(items)
    assert summary["total"] == 3
    assert summary["counts"]["written_questions"] == 1
    assert summary["counts"]["law_initiatives"] == 1
    assert summary["counts"]["budget_initiatives"] == 1
    assert summary["counts"]["other"] == 0
    assert summary["answered_questions"] == 1
    assert summary["pending"] == 1
    assert [i["id"] for i in summary["latest"]] == [
        "LA 50/2026 vp",
        "KK 500/2026 vp",
        "TAA 300/2026 vp",
    ]
