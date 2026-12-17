"""Tests for the whole-chamber view (fictional agenda)."""

from __future__ import annotations

from pathlib import Path

from custom_components.eduskunta.chamber import (
    group_code,
    meeting_from_doc,
    parse_agenda,
    speakers_aggregation,
    top_speakers,
)

PAGE = (Path(__file__).parent / "fixtures" / "agenda.html").read_text("utf-8")


def test_parse_agenda_keeps_real_items():
    items = parse_agenda(PAGE)
    assert [i["number"] for i in items] == ["2", "3"]
    first = items[0]
    assert first["title"] == "Hallituksen esitys esimerkkilaiksi"
    assert first["matter"] == "HE 280/2026 vp"
    assert first["matter_url"].endswith("HE%20280%2F2026%20vp")
    assert first["stage"] == "Toinen käsittely"
    assert first["note"] == "(mietintöön sisältyy vastalause)"
    assert items[1]["title"] == "Valiokunnan täydennysvaali"
    assert items[1]["matter"] is None
    assert items[1]["note"] is None
    assert parse_agenda("") == []


def test_meeting_from_doc():
    meeting = meeting_from_doc(
        {
            "edktunnus": "EDK-2026-AK-1",
            "eduskuntatunnus": "PeVE 136/2026 vp",
            "asiakirjatyyppinimi": "Esityslista",
            "laadintapvm": "2026-12-18",
            "nimeketeksti": "Perjantai 18.12.2026 klo 7.30",
            "toimijaLaatija": {"yhteiso": "perustuslakivaliokunta"},
        }
    )
    assert meeting["body"] == "Perustuslakivaliokunta"
    assert meeting["time"] == "07:30"
    assert meeting["plenary"] is False
    assert meeting["url"].endswith("EDK-2026-AK-1")
    plenary = meeting_from_doc(
        {
            "edktunnus": "EDK-2026-AK-2",
            "eduskuntatunnus": "PJ 136/2026 vp",
            "asiakirjatyyppinimi": "Päiväjärjestys",
            "laadintapvm": "2026-12-18",
            "nimeketeksti": "Perjantai 18.12.2026 klo 10.00",
            "toimijaLaatija": {"yhteiso": "Täysistunto"},
        }
    )
    assert plenary["plenary"] is True
    assert meeting_from_doc({"asiakirjatyyppinimi": "Pöytäkirja"}) is None


def test_top_speakers():
    assert group_code("KOK01~KANSALLISEN KOKOOMUKSEN EDUSKUNTARYHMÄ") == "kok"
    assert group_code(None) is None
    agg = speakers_aggregation("2026-11-17")
    assert agg["unique"]["filter"]["and"][0]["fromDate"] == "2026-11-17"
    speakers = top_speakers(
        {
            "results": [
                {
                    "key": {
                        "puhujaHenkilonro": "2",
                        "puhujaEtunimi": "Teppo",
                        "puhujaSukunimi": "Testaaja",
                        "puhujaEduskuntaryhma_tunnus": "SD01~X",
                    },
                    "docCount": 5,
                },
                {
                    "key": {
                        "puhujaHenkilonro": "1",
                        "puhujaEtunimi": "Maija",
                        "puhujaSukunimi": "Malli",
                        "puhujaEduskuntaryhma_tunnus": "KOK01~Y",
                    },
                    "docCount": 9,
                },
                {"key": {}, "docCount": 99},
            ]
        }
    )
    assert speakers == [
        {"member_id": "1", "name": "Maija Malli", "group": "kok", "count": 9},
        {"member_id": "2", "name": "Teppo Testaaja", "group": "sd", "count": 5},
    ]
