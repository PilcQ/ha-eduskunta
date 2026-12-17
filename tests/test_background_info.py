"""Tests for the member background (profile + Wikidata)."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path

from custom_components.eduskunta.background import age, background, build_query, parse_wikidata

DATA = json.loads((Path(__file__).parent / "fixtures" / "wikidata.json").read_text("utf-8"))


def test_query_lists_members_as_strings():
    query = build_query(["1432", "1297"])
    assert 'VALUES ?mp { "1432" "1297" }' in query
    assert "wdt:P2181" in query
    assert "https://sv.wikipedia.org/" in query


def test_parse_merges_rows_and_skips_imprecise_dates():
    result = parse_wikidata(DATA)
    kilpi = result["1432"]
    assert kilpi["birth_date"] == "1969-05-19"
    assert kilpi["website"] == "https://www.markokilpi.com/"
    assert kilpi["social"]["instagram"]["url"] == "https://www.instagram.com/marko_kilpi/"
    assert kilpi["social"]["facebook"]["handle"].startswith("Kirjailija")
    assert kilpi["wikipedia"]["sv"].endswith("Marko_Kilpi")
    assert kilpi["wikidata_url"] == "https://www.wikidata.org/wiki/Q11881126"
    other = result["9999"]
    assert other["birth_date"] is None  # year precision only
    assert other["social"]["mastodon"]["url"] == "https://example.social/@user"
    assert other["social"]["x"]["url"] == "https://x.com/esimerkki"


def test_age():
    assert age("1969-05-19", 1969, date(2026, 5, 18)) == 56
    assert age("1969-05-19", 1969, date(2026, 5, 19)) == 57
    assert age(None, 1969, date(2026, 1, 1)) == 57
    assert age(None, None, date(2026, 1, 1)) is None


def test_background_without_wikidata():
    data = background(
        {"syntymavuosi": 1980, "ammatti": {"fi": "opettaja", "sv": "lärare"}, "tyoura": []},
        None,
        "sv",
        date(2026, 12, 17),
    )
    assert data["age"] == 46
    assert data["profession"] == "lärare"
    assert data["social"] == []
    assert data["wikipedia_url"] is None
