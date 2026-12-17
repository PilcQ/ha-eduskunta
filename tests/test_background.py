"""Tests for campaign funding disclosures and declarations of interest."""

from pathlib import Path

from custom_components.eduskunta.funding import (
    Disclosure,
    find_disclosure,
    parse_disclosures,
)
from custom_components.eduskunta.interests import parse_interests

FIXTURES = Path(__file__).parent / "fixtures"
DECLARATIONS = (FIXTURES / "funding_declarations.csv").read_text("utf-8")
DONORS = (FIXTURES / "funding_donors.csv").read_text("utf-8")


def test_parse_and_match_disclosures():
    disclosures = parse_disclosures(DECLARATIONS, DONORS)
    assert len(disclosures) == 2
    matti = find_disclosure(disclosures, "Matti", "Meikäläinen")
    assert matti is not None
    assert matti.totals["total_costs"] == 22278.92
    assert matti.totals["own_funds"] == 4822.92
    assert matti.totals["party"] is None
    assert matti.support_group == "Matin tukiryhmä"
    assert matti.donors[0] == {
        "name": "Liisa Lahjoittaja",
        "amount": 7480.0,
        "source": "private_persons",
    }
    assert matti.donors[1]["source"] == "other"
    assert find_disclosure(disclosures, "Juhani", "Meikäläinen") is matti
    assert find_disclosure(disclosures, "Pekka", "Meikäläinen") is None
    assert Disclosure.from_dict(matti.to_dict()) == matti


def test_html_page_is_not_a_disclosure():
    assert parse_disclosures("<!doctype html><html></html>", "") == []


PROFILE = {
    "sidonnaisuudet": {
        "fi": [
            {
                "sidonta": "Esimerkki Oy, hallituksen jäsen",
                "ryhmaotsikko": "Hallinto- ja luottamustehtävät",
                "vuosi": "2025",
                "ilmoitusTyyppi": "sidonnaisuusilmoitus",
                "jarjestys": 5,
            },
            {
                "sidonta": "Ei ilmoitettavia sidonnaisuuksia",
                "ryhmaotsikko": "Muut sidonnaisuudet",
                "vuosi": "2025",
                "ilmoitusTyyppi": "sidonnaisuusilmoitus",
                "jarjestys": 12,
            },
            {
                "sidonta": "Esimerkkikunta 1 234,50 euroa",
                "ryhmaotsikko": "Edustajantoimeen kuulumattomista tehtävistä saadut tulot",
                "vuosi": "2025",
                "ilmoitusTyyppi": "tuloilmoitus",
                "jarjestys": 14,
            },
            {
                "sidonta": (
                    "Ilmoitettu: 19.11.2026. Antaja: Esimerkkiyhdistys. Kuvaus: Seminaari ja "
                    "illallinen, 1 195,00 euroa. Käyttöaika: 18.11.2026 - 19.11.2026. "
                ),
                "ryhmaotsikko": "Lahjailmoitus",
                "vuosi": "2026",
                "ilmoitusTyyppi": "lahjailmoitus",
                "jarjestys": 23,
            },
            {
                "sidonta": None,
                "ryhmaotsikko": "Sidonnaisuusilmoitus on vuodelta 2025",
                "vuosi": None,
                "ilmoitusTyyppi": None,
            },
        ],
        "sv": [
            {
                "sidonta": "Esimerkki Oy, styrelsemedlem",
                "ryhmaotsikko": "Förvaltnings- eller förtroendeuppdrag",
                "vuosi": "2025",
                "ilmoitusTyyppi": "sidonnaisuusilmoitus",
                "jarjestys": 5,
            },
            {
                "sidonta": "Inga bindningar att anmäla",
                "ryhmaotsikko": "Övriga bindningar",
                "vuosi": "2025",
                "ilmoitusTyyppi": "sidonnaisuusilmoitus",
                "jarjestys": 12,
            },
        ],
    }
}


def test_interests_grouped_and_gifts_parsed():
    data = parse_interests(PROFILE, "fi")
    assert data["count"] == 1
    assert data["year"] == "2025"
    assert data["interests"] == [
        {"heading": "Hallinto- ja luottamustehtävät", "items": ["Esimerkki Oy, hallituksen jäsen"]}
    ]
    assert data["income"][0]["items"] == ["Esimerkkikunta 1 234,50 euroa"]
    gift = data["gifts"][0]
    assert gift["giver"] == "Esimerkkiyhdistys"
    assert gift["value"] == 1195.0
    assert gift["description"] == "Seminaari ja illallinen"
    sv = parse_interests(PROFILE, "sv")
    assert sv["interests"][0]["items"] == ["Esimerkki Oy, styrelsemedlem"]
    assert sv["gifts"][0]["value"] == 1195.0
