"""Shared fixtures: synthetic Eduskunta API responses shaped like the real ones."""

from __future__ import annotations

import asyncio
import functools
import importlib
from typing import Any

import pytest

BALLOT_FI = {"yes": "Jaa", "no": "Ei", "blank": "Tyhjää", "absent": "Poissa"}
BALLOT_SV = {"yes": "Ja", "no": "Nej", "blank": "Blankt", "absent": "Frånvarande"}

# henkilonumero -> (first, last, group abbreviation)
MEMBERS = {
    "1432": ("Marko", "Kilpi", "kok"),
    "1504": ("Pauli", "Aalto-Setälä", "kok"),
    "1500": ("Anna", "Kokoomus", "kok"),
    "970": ("Marko", "Asell", "sd"),
    "971": ("Sanna", "Demari", "sd"),
    "1306": ("Anders", "Adlercreutz", "r"),
}
GROUP_NAMES = {
    "kok": "Kansallisen kokoomuksen eduskuntaryhmä",
    "sd": "Sosialidemokraattinen eduskuntaryhmä",
    "r": "Ruotsalainen eduskuntaryhmä",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in every test."""
    return


def make_vote(
    session: int,
    number: int,
    ballots: dict[str, str],
    *,
    when: str = "2026-12-15T10:31:42.540+02:00",
    item: str = "Hallituksen esitys eduskunnalle laiksi kalastuslain muuttamisesta",
    matter: str = "HE 280/2026 vp",
    cancelled: bool = False,
) -> dict[str, Any]:
    """One vote object as returned by search and taysistunnot endpoints."""
    events = []
    for person, ballot in ballots.items():
        first, last, group = MEMBERS[person]
        events.append(
            {
                "vaalipiiri": {"fi": "Uudenmaan vaalipiiri", "sv": "Nylands valkrets"},
                "eduskuntaryhma": {"fi": GROUP_NAMES[group], "sv": GROUP_NAMES[group]},
                "sukupuoli": {"fi": "Mies", "sv": "Man"},
                "kayttaytyminen": {"fi": BALLOT_FI[ballot], "sv": BALLOT_SV[ballot]},
                "henkilonumero": person,
                "sukunimi": last,
                "etunimi": first,
                "edkryhmalyhenne": {"fi": group, "sv": group},
            }
        )
    count = {b: sum(1 for v in ballots.values() if v == b) for b in BALLOT_FI}
    return {
        "id": f"2026-{session}-{number}",
        "istunnonTunniste": f"2026-{session}",
        "paivajarjestyksenotsikko": {"fi": "Tiistai 15.12.2026 klo 10.00"},
        "aanestysotsikko": {
            "fi": "Lakiehdotuksen hyväksyminen JAA / hylkääminen EI",
            "sv": "Lagförslaget godkänns JA / förkastas NEJ",
        },
        "istuntovpvuosi": "2026",
        "istuntonumero": str(session),
        "aanestysnumero": str(number),
        "aanestysalkuaika": when,
        "aanestysmitatoity": cancelled,
        "kohta": {
            "kasittelyotsikkonimi": {"fi": "Toinen käsittely", "sv": "Andra behandlingen"},
            "otsikko": {"fi": item, "sv": "Regeringens proposition"},
            "asiakirjat": {"paaasiakirjaEduskuntatunnus": {"fi": matter, "sv": "RP 280/2026 rd"}},
        },
        "aanestystapahtumat": events,
        "aanestystulos": {
            "jaa": count["yes"],
            "ei": count["no"],
            "tyhjia": count["blank"],
            "poissa": count["absent"],
            "yhteensa": len(ballots),
        },
    }


def search_payload(votes: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "searchMetadata": {"totalResultCount": len(votes), "actualResultCount": len(votes)},
        "results": [{"id": v["id"], "type": "Aanestys", "aanestys": v} for v in votes],
    }


def member_payload(person: str = "1432") -> dict[str, Any]:
    first, last, group = MEMBERS[person]
    return {
        "henkilonro": person,
        "etunimet": first,
        "sukunimi": last,
        "kutsumanimi": first,
        "kotikunta": "Kuopio",
        "syntymavuosi": 1969,
        "syntymapaikka": "Rovaniemi",
        "koulutukset": [
            {
                "vuosi": None,
                "nimi": {"fi": "Poliisin ammattitutkinto", "en": "Bachelor of Police Services"},
                "oppilaitos": {"fi": None, "sv": None, "en": None},
            }
        ],
        "tyoura": {"fi": [{"tyopaikka": "Mediafactory, toimitusjohtaja", "aikajakso": None}]},
        "ammatti": {"fi": "poliisi, kirjailija", "sv": "polis, författare", "en": "police officer"},
        "sahkoposti": "marko.kilpi@eduskunta.fi",
        "puhelinnumero": "09 432 3088",
        "edustajantoimenTila": "Nykyinen",
        "viimeisinEduskuntaryhma": {
            "nimi": {"fi": GROUP_NAMES[group], "sv": "Samlingspartiets riksdagsgrupp"},
            "alkupvm": "2019-04-17",
            "loppupvm": None,
        },
        "edustajatoimet": [{"alkupvm": "2019-04-17", "loppupvm": None}],
        "viimeisinVaalipiiri": {
            "nimi": {"fi": "Savo-Karjalan vaalipiiri", "sv": "Savolax-Karelens valkrets"}
        },
        "valiokuntajasenyydet": [
            {
                "rooli": {"fi": "Jäsen", "sv": "medlem"},
                "valiokuntaNimi": {"fi": "Valtiovarainvaliokunta", "sv": "Finansutskottet"},
                "alkupvm": "2023-06-28",
                "loppupvm": None,
            },
            {
                "rooli": {"fi": "Jäsen", "sv": "medlem"},
                "valiokuntaNimi": {"fi": "Lakivaliokunta", "sv": "Lagutskottet"},
                "alkupvm": "2019-06-18",
                "loppupvm": "2023-04-04",
            },
        ],
        "nykyinenMinisteriys": {"fi": None, "sv": None, "en": None},
    }


REFERENCE_MEMBERS = [
    {"tunnus": p, "nimi": f, "sukunimi": s, "aktiivinen": True} for p, (f, s, _) in MEMBERS.items()
] + [{"tunnus": "1", "nimi": "Vanha", "sukunimi": "Edustaja", "aktiivinen": False}]

TERMS = [
    {"tunnus": "2019 - 2022", "alkupvm": "2019-04-17", "loppupvm": "2023-04-04"},
    {"tunnus": "2023 -", "alkupvm": "2023-04-05", "loppupvm": None},
]


# Slow parsing that must run in an executor thread, never in Home Assistant's event loop.
# Add every new parser here as "module used from.function".
PARSERS = [
    "custom_components.eduskunta.api._decode_text",
    "custom_components.eduskunta.api._load_json",
    "custom_components.eduskunta.coordinator._parse_initiatives",
    "custom_components.eduskunta.coordinator._parse_sessions",
    "custom_components.eduskunta.coordinator._parse_speeches",
    "custom_components.eduskunta.coordinator.parse_terms",
    "custom_components.eduskunta.coordinator.parse_wikidata",
    "custom_components.eduskunta.coordinator.summarize",
    "custom_components.eduskunta.coordinator.member_contacts",
    "custom_components.eduskunta.coordinator.parse_agenda",
    "custom_components.eduskunta.coordinator.parse_broadcasts",
    "custom_components.eduskunta.coordinator.parse_disclosures",
    "custom_components.eduskunta.coordinator.parse_live_session",
    "custom_components.eduskunta.coordinator.parse_roll_call",
    "custom_components.eduskunta.coordinator.parse_stream_url",
]


def _only_outside_event_loop(func, name):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return func(*args, **kwargs)
        raise AssertionError(f"{name} ran in the event loop; use an executor job")

    return wrapper


@pytest.fixture(autouse=True)
def no_parsing_in_event_loop(monkeypatch):
    """Fail every test in which a parser blocks the event loop."""
    for name in PARSERS:
        module, _, attribute = name.rpartition(".")
        owner = importlib.import_module(module)
        guarded = _only_outside_event_loop(getattr(owner, attribute), name)
        monkeypatch.setattr(owner, attribute, guarded)
