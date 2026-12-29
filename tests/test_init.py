"""Integration tests: config flow, setup, sensors, events and the bundled card."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import re

from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.eduskunta.broadcast import BROADCAST_PAGE
from custom_components.eduskunta.const import (
    API_BASE,
    CONF_CLOSE_MARGIN,
    CONF_MEMBERS,
    DOMAIN,
    EVENT_BROADCAST_STARTED,
    EVENT_MEMBER_SPEAKING,
    EVENT_MEMBER_SPEECH,
    EVENT_MEMBER_VOTE,
    EVENT_NEW_VOTE,
)

from .conftest import (
    REFERENCE_MEMBERS,
    TERMS,
    make_vote,
    member_payload,
    search_payload,
)
from .test_broadcast import make_event_page, make_page

SEARCH = f"{API_BASE}/search"
COUNT = f"{API_BASE}/search/count"

BALLOTS = {"1432": "no", "1504": "yes", "1500": "yes", "970": "no", "971": "no", "1306": "yes"}
OLDER = make_vote(
    133,
    40,
    {**BALLOTS, "1432": "yes", "1306": "absent"},
    when="2026-12-15T10:20:00.000+02:00",
    item="Edellinen asia",
)
LATEST = make_vote(133, 41, BALLOTS)


@pytest.fixture(autouse=True)
def fast(monkeypatch) -> None:
    monkeypatch.setattr("custom_components.eduskunta.coordinator.BACKFILL_PAUSE", 0)
    monkeypatch.setattr("custom_components.eduskunta.api.RETRY_DELAY", 0)


@pytest.fixture
def frozen(freezer: FrozenDateTimeFactory, hass: HomeAssistant) -> FrozenDateTimeFactory:
    freezer.move_to(datetime(2026, 12, 16, 9, 0, tzinfo=dt_util.UTC))
    return freezer


AGENDAS = [
    {
        "eduskuntatunnus": f"PJ {n}/2026 vp",
        "laadintapvm": day,
        "nimeketeksti": title,
        "edktunnus": f"EDK-2026-AK-{n}",
        "asiakirjatyyppinimi": "Päiväjärjestys",
        "kielikoodi": "fi",
        "toimijaLaatija": {"yhteiso": "Täysistunto"},
    }
    for n, day, title in (
        (134, "2026-12-16", "Keskiviikko 16.12.2026 klo 10.00"),
        (135, "2026-12-17", "Torstai 17.12.2026 klo 10.00"),
    )
]


ROLL_CALL = {
    "edktunnus": "EDK-2026-AK-900",
    "asiakirjatyyppinimi": "Nimenhuutoraportti",
    "laadintapvm": "2026-12-16",
    "nimeketeksti": "Nimenhuutoraportti keskiviikko 16.12.2026 klo 10.00",
    "kielikoodi": "fi",
}
FIXTURES = Path(__file__).parent / "fixtures"
ROLL_CALL_PAGE = (FIXTURES / "roll_call.html").read_text("utf-8")


FUNDING = (
    "https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/"
    "haetietoavaalirahoitusilmoituksista/tutkitietoaineistoja/eduskuntavaalit{y}/"
)


COMMITTEE_AGENDA = {
    "edktunnus": "EDK-2026-AK-500",
    "eduskuntatunnus": "PeVE 136/2026 vp",
    "asiakirjatyyppinimi": "Esityslista",
    "laadintapvm": "2026-12-16",
    "nimeketeksti": "Keskiviikko 16.12.2026 klo 9.00",
    "kielikoodi": "fi",
    "toimijaLaatija": {"yhteiso": "valtiovarainvaliokunta"},
    "viimeisinJulkaisuajankohta": "2026-12-15T12:00:00Z",
}
WORK = json.loads((FIXTURES / "work.json").read_text("utf-8"))


def mock_api(
    aioclient_mock: AiohttpClientMocker, votes: list[dict], speeches: int = 1, live: int = 0
) -> None:
    aioclient_mock.get(BROADCAST_PAGE, text=make_page(plenary_state=live))
    aioclient_mock.get(
        "https://verkkolahetys.eduskunta.fi/fi/taysistunnot/taysistunto-135-2026",
        text=make_event_page(),
    )
    payload = search_payload(votes)
    payload["results"] += [
        {"type": "Puheenvuoro", "puheenvuoro": s} for s in WORK["speeches"][-speeches:]
    ]
    payload["results"] += [
        {"type": "Valtiopaivaasia", "valtiopaivaasia": v} for v in WORK["initiatives"]
    ]
    payload["results"].append({"type": "Asiakirja", "asiakirja": COMMITTEE_AGENDA})
    for n in (134, 135):
        aioclient_mock.get(
            f"{API_BASE}/asiakirjat/edktunnus/EDK-2026-AK-{n}/html",
            text=(FIXTURES / "agenda.html").read_text("utf-8"),
        )
    aioclient_mock.get(
        f"{API_BASE}/asiakirjat/edktunnus/EDK-2026-AK-500/html",
        text=(FIXTURES / "agenda.html").read_text("utf-8"),
    )
    aioclient_mock.post(
        f"{API_BASE}/aggregations/unique-by",
        json={
            "results": [
                {
                    "key": {
                        "puhujaHenkilonro": "1432",
                        "puhujaEtunimi": "Marko",
                        "puhujaSukunimi": "Kilpi",
                        "puhujaEduskuntaryhma_tunnus": "KOK01~KOKOOMUS",
                    },
                    "docCount": 12,
                }
            ]
        },
    )
    payload["results"] += [{"type": "Asiakirja", "asiakirja": a} for a in AGENDAS]
    payload["results"].append({"type": "Asiakirja", "asiakirja": ROLL_CALL})
    aioclient_mock.post(SEARCH, json=payload)
    aioclient_mock.get(f"{API_BASE}/asiakirjat/edktunnus/EDK-2026-AK-900/html", text=ROLL_CALL_PAGE)
    aioclient_mock.get(FUNDING.format(y=2027) + "E_VI_eduskuntavaalit2027.csv", status=404)
    aioclient_mock.get(
        FUNDING.format(y=2023) + "E_VI_eduskuntavaalit2023.csv",
        text=(FIXTURES / "funding_declarations.csv").read_text("utf-8"),
    )
    aioclient_mock.get(
        FUNDING.format(y=2023) + "RAHOITUSRIVIT_E_VI_eduskuntavaalit2023.csv",
        text=(FIXTURES / "funding_donors.csv").read_text("utf-8"),
    )
    lobbying = "https://public.api.avoimuusrekisteri.fi"
    aioclient_mock.get(
        f"{lobbying}/open-data-term/all",
        text=(FIXTURES / "lobbying_terms.json").read_text("utf-8"),
    )
    for term in (5, 4):
        aioclient_mock.get(
            f"{lobbying}/open-data-target/all/{term}",
            text=(FIXTURES / "lobbying_targets.json").read_text("utf-8"),
        )
        aioclient_mock.get(
            f"{lobbying}/open-data-activity-notification/term/{term}",
            text=(FIXTURES / "lobbying_notifications.json").read_text("utf-8"),
        )
    aioclient_mock.get(
        "https://query.wikidata.org/sparql",
        text=(FIXTURES / "wikidata.json").read_text("utf-8"),
    )
    aioclient_mock.post(COUNT, json={"count": 10})
    aioclient_mock.get(f"{API_BASE}/kansanedustajat/1432", json=member_payload("1432"))
    aioclient_mock.get(f"{API_BASE}/reference-data/vaalikaudet", json=TERMS)
    aioclient_mock.get(f"{API_BASE}/reference-data/kansanedustajat", json=REFERENCE_MEMBERS)


async def _setup(
    hass: HomeAssistant, members: list[str] | None = None, **extra: list[str]
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Eduskunta",
        data={},
        options={
            CONF_MEMBERS: ["1432"] if members is None else members,
            CONF_CLOSE_MARGIN: 10,
            **extra,
        },
        unique_id=DOMAIN,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_user_flow(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, [LATEST])
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    options = result["data_schema"].schema[CONF_MEMBERS].config["options"]
    assert {"value": "1432", "label": "Kilpi Marko"} in options
    assert all(o["value"] != "1" for o in options)  # former members are not offered
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MEMBERS: ["1432"], CONF_CLOSE_MARGIN: 5}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        CONF_MEMBERS: ["1432"],
        CONF_CLOSE_MARGIN: 5,
        "notify_services": [],
        "notify_events": [],
    }
    await hass.async_block_till_done()


async def test_flow_cannot_connect(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{API_BASE}/reference-data/kansanedustajat", status=500)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_sensors(hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker) -> None:
    mock_api(aioclient_mock, [LATEST, OLDER])
    await _setup(hass)

    latest = hass.states.get("sensor.eduskunta_latest_vote")
    assert latest.state == "3–3"
    assert latest.attributes["margin"] == 0
    assert latest.attributes["matter"] == "HE 280/2026 vp"
    assert (
        latest.attributes["matter_url"]
        == "https://www.eduskunta.fi/asiat-ja-aanestykset/valtiopaivaasiat/HE%20280%2F2026%20vp"
    )
    assert latest.attributes["groups"]["kok"]["majority"] == "yes"
    assert latest.attributes["recent"][0]["vote_id"] == "2026-133-40"
    assert latest.attributes["recent"][0]["matter_url"].endswith("HE%20280%2F2026%20vp")
    assert hass.states.get("binary_sensor.eduskunta_close_vote").state == "on"
    assert hass.states.get("sensor.eduskunta_latest_vote_time").state.startswith("2026-12-15T08:31")
    # 12 seats, one absent.
    assert float(hass.states.get("sensor.eduskunta_average_attendance_12_months").state) == (
        round(100 * 11 / 12, 1)
    )

    session_break = hass.states.get("binary_sensor.eduskunta_session_break")
    assert session_break.state == "off"
    assert session_break.attributes["sitting_today"] is True
    next_session = hass.states.get("sensor.eduskunta_next_plenary_session")
    assert next_session.state == "2026-12-17"
    assert next_session.attributes["next_session_time"] == "10:00"
    assert next_session.attributes["agenda"] == "PJ 135/2026 vp"
    assert next_session.attributes["agenda_url"].endswith("EDK-2026-AK-135")

    group = hass.states.get("sensor.marko_kilpi_parliamentary_group")
    assert group.attributes["entity_picture"] == (
        "https://www.eduskunta.fi/api/memberImages/1432/jpg"
    )
    assert group.attributes["photo_url"] == group.attributes["entity_picture"]

    # The test MP has no disclosure in the fixture: the sensor says so.
    funding_state = hass.states.get("sensor.marko_kilpi_campaign_costs")
    assert funding_state.state == "unknown"
    assert funding_state.attributes["election"] == 2023
    assert funding_state.attributes["declared"] is False
    assert hass.states.get("sensor.marko_kilpi_declared_interests") is not None

    agenda = hass.states.get("sensor.eduskunta_plenary_agenda")
    assert agenda.state == "2"
    assert agenda.attributes["agenda"] == "PJ 134/2026 vp"
    assert agenda.attributes["time"] == "10:00"
    assert agenda.attributes["items"][0]["stage"] == "Toinen käsittely"

    meetings = hass.states.get("sensor.eduskunta_committee_meetings")
    assert meetings.state == "1"
    meeting = meetings.attributes["meetings"][0]
    assert meeting["body"] == "Valtiovarainvaliokunta"
    assert meeting["time"] == "09:00"
    assert meeting["item_count"] == 2
    assert meeting["items"][0]["matter"] == "HE 280/2026 vp"
    assert meeting["followed_members"] == ["Marko Kilpi"]
    speakers = hass.states.get("sensor.eduskunta_speeches_in_the_last_30_days")
    assert speakers.state == "12"
    assert speakers.attributes["since"] == "2026-11-16"
    assert speakers.attributes["speakers"][0]["followed"] is True
    assert speakers.attributes["speakers"][0]["group"] == "kok"

    speeches = hass.states.get("sensor.marko_kilpi_speeches_this_term")
    assert speeches.state == "10"
    assert speeches.attributes["last_12_months"] == 10
    assert speeches.attributes["speeches"][0]["matter"] == "HE 280/2026 vp"
    initiatives = hass.states.get("sensor.marko_kilpi_initiatives_and_questions_this_term")
    assert initiatives.state == "3"
    assert initiatives.attributes["written_questions"] == 1
    assert initiatives.attributes["answered_questions"] == 1
    assert initiatives.attributes["latest"][0]["id"] == "LA 50/2026 vp"
    assert "ids" not in initiatives.attributes

    background = hass.states.get("sensor.marko_kilpi_background")
    assert background.state == "57"
    assert background.attributes["birth_date"] == "1969-05-19"
    assert background.attributes["birthplace"] == "Rovaniemi"
    assert background.attributes["education"][0]["name"] == "Bachelor of Police Services"
    assert background.attributes["career"][0]["position"] == "Mediafactory, toimitusjohtaja"
    assert background.attributes["website"] == "https://www.markokilpi.com/"
    assert background.attributes["social"][0]["url"] == "https://www.instagram.com/marko_kilpi/"
    assert background.attributes["wikipedia_url"].startswith("https://en.wikipedia.org/")

    # Lobbying runs in the background; the fictional register names nobody real.
    await hass.async_block_till_done(wait_background_tasks=True)
    lobbying = hass.states.get("sensor.marko_kilpi_lobbying_contacts")
    assert lobbying.state == "0"
    assert lobbying.attributes["term_start"] == "2026-01-01"
    assert lobbying.attributes["term_end"] == "2026-06-30"
    assert lobbying.attributes["previous_terms"] == [
        {"term_start": "2025-07-01", "term_end": "2025-12-31", "count": 0}
    ]

    roll_call = hass.states.get("sensor.marko_kilpi_latest_roll_call")
    assert roll_call.state == "absent_personal"
    assert roll_call.attributes["date"] == "2026-12-16"
    assert roll_call.attributes["count_absent_personal"] == 1
    assert roll_call.attributes["report_url"].endswith("EDK-2026-AK-900")

    ballot = hass.states.get("sensor.marko_kilpi_latest_vote")
    assert ballot.state == "no"
    assert ballot.attributes["group_majority"] == "yes"
    assert ballot.attributes["deviated"] is True
    assert hass.states.get("binary_sensor.marko_kilpi_voted_against_own_group").state == "on"
    assert hass.states.get("binary_sensor.marko_kilpi_present_in_latest_vote").state == "on"

    deviation = hass.states.get("sensor.marko_kilpi_party_line_deviation_12_months")
    assert float(deviation.state) == 50.0
    assert deviation.attributes["last_deviation"]["vote_id"] == "2026-133-41"

    assert float(hass.states.get("sensor.marko_kilpi_attendance_12_months").state) == 100.0
    term = hass.states.get("sensor.marko_kilpi_attendance_electoral_term")
    assert float(term.state) == 75.0  # 10 of each ballot
    assert term.attributes["yes_share"] == 25.0
    assert term.attributes["term_start"] == "2023-04-05"

    group = hass.states.get("sensor.marko_kilpi_parliamentary_group")
    assert group.state == "Kansallisen kokoomuksen eduskuntaryhmä"
    assert group.attributes["electoral_district"] == "Savo-Karjalan vaalipiiri"
    assert [c["name"] for c in group.attributes["committees"]] == ["Valtiovarainvaliokunta"]
    assert group.attributes["profile_url"].endswith("/kansanedustajat/1432")


async def test_new_vote_fires_events(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_api(aioclient_mock, [OLDER])
    await _setup(hass)
    assert hass.states.get("sensor.marko_kilpi_latest_vote").state == "yes"

    new_votes = async_capture_events(hass, EVENT_NEW_VOTE)
    member_votes = async_capture_events(hass, EVENT_MEMBER_VOTE)
    aioclient_mock.clear_requests()
    mock_api(aioclient_mock, [LATEST, OLDER])
    frozen.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.marko_kilpi_latest_vote").state == "no"
    assert len(new_votes) == 1
    assert new_votes[0].data["vote_id"] == "2026-133-41"
    assert new_votes[0].data["close"] is True
    assert len(member_votes) == 1
    data = member_votes[0].data
    assert data["member"] == "Marko Kilpi"
    assert data["ballot"] == "no"
    assert data["deviated"] is True
    assert data["present"] is True
    assert data["ballot_text"] == "No"
    assert data["group_majority_text"] == "Yes"
    assert data["result"] == new_votes[0].data["result"]
    assert data["passed"] == new_votes[0].data["passed"]
    assert data["matter_url"].startswith("https://www.eduskunta.fi/")


async def test_builtin_notifications(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    mock_api(aioclient_mock, [OLDER], live=3)
    await _setup(
        hass,
        notify_services=["notify.mobile_app_phone"],
        notify_events=["vote", "broadcast"],
    )
    aioclient_mock.clear_requests()
    mock_api(aioclient_mock, [LATEST, OLDER], live=0)
    frozen.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    titles = [c.data["title"] for c in calls]
    assert "Marko Kilpi voted No" in titles
    assert "Eduskunta live" in titles
    vote = next(c.data for c in calls if c.data["title"].startswith("Marko"))
    assert "AGAINST the group line" in vote["message"]
    assert "Result " in vote["message"]
    assert vote["data"]["clickAction"].startswith("https://www.eduskunta.fi/")
    # Close votes and speeches were not picked.
    assert len(calls) == 2


async def test_options_offer_notify_services(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    async_mock_service(hass, "notify", "mobile_app_phone")
    mock_api(aioclient_mock, [LATEST])
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = result["data_schema"].schema
    services = next(v for k, v in schema.items() if k == "notify_services")
    assert "mobile_app_phone" in [str(o) for o in services.config["options"]]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_MEMBERS: ["1432"],
            CONF_CLOSE_MARGIN: 10,
            "notify_services": ["notify.mobile_app_phone"],
            "notify_events": ["speech"],
        },
    )
    assert entry.options["notify_services"] == ["mobile_app_phone"]
    assert entry.options["notify_events"] == ["speech"]


async def test_new_speech_fires_event(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_api(aioclient_mock, [OLDER], speeches=1)
    await _setup(hass)
    events = async_capture_events(hass, EVENT_MEMBER_SPEECH)
    aioclient_mock.clear_requests()
    mock_api(aioclient_mock, [OLDER], speeches=2)
    frozen.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(events) == 1
    assert events[0].data["member"] == "Marko Kilpi"
    assert events[0].data["id"] == "PUH 133/2026/3.2/1/1"
    assert events[0].data["matter"] == "HE 280/2026 vp"


async def test_live_broadcast(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_api(aioclient_mock, [OLDER], live=3)
    await _setup(hass)
    state = hass.states.get("binary_sensor.eduskunta_live_broadcast")
    assert state.state == "off"
    assert state.attributes["next"]["url"].endswith("/taysistunnot/taysistunto-135-2026")
    events = async_capture_events(hass, EVENT_BROADCAST_STARTED)

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock, [OLDER], live=0)
    frozen.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    state = hass.states.get("binary_sensor.eduskunta_live_broadcast")
    assert state.state == "on"
    assert state.attributes["title"] == "Täysistunto 17.12.2026 klo 10"
    assert state.attributes["channel"] == "plenary"
    assert state.attributes["stream_url"].endswith("/playlist.m3u8")
    assert state.attributes["next"]["url"].endswith("taysistunto-136-2026")
    assert len(events) == 1
    assert events[0].data["url"].endswith("taysistunto-135-2026")
    assert state.attributes["current_speaker"]["name"] == "Marko Kilpi"
    assert state.attributes["current_item"]["stage"] == "Ainoa käsittely"


async def test_followed_member_speaking_now(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    events = async_capture_events(hass, EVENT_MEMBER_SPEAKING)
    mock_api(aioclient_mock, [OLDER], live=0)
    await _setup(hass, notify_services=["mobile_app_phone"], notify_events=["speaking"])
    assert events == []  # already speaking when Home Assistant started

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        "https://verkkolahetys.eduskunta.fi/fi/taysistunnot/taysistunto-135-2026",
        text=make_event_page().replace("19:39:52", "19:45:00"),
    )
    mock_api(aioclient_mock, [OLDER], live=0)
    frozen.tick(timedelta(seconds=46))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(events) == 1
    assert events[0].data["member"] == "Marko Kilpi"
    assert events[0].data["topic"].startswith("Pääluokka 32")
    assert [c.data["title"] for c in calls] == ["Marko Kilpi is speaking now, live"]

    # The same speech is not announced again on the next live check.
    frozen.tick(timedelta(seconds=46))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    frozen.tick(timedelta(seconds=46))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(events) == 1


async def test_latest_recording(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_api(aioclient_mock, [OLDER], live=1)
    await _setup(hass)
    state = hass.states.get("binary_sensor.eduskunta_live_broadcast")
    assert state.state == "off"
    recording = state.attributes["latest_recording"]
    assert recording["title"] == "Täysistunto 17.12.2026 klo 10"
    assert recording["stream_url"].endswith("/playlist.m3u8")


async def test_history_is_stored(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker, hass_storage
) -> None:
    mock_api(aioclient_mock, [LATEST, OLDER])
    entry = await _setup(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert {v["id"] for v in stored["votes"]} == {"2026-133-41", "2026-133-40"}
    assert stored["backfill_done"] is True


async def test_api_failure_retries_setup(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(SEARCH, status=503)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={CONF_MEMBERS: []})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY


async def test_options_change_members(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_api(aioclient_mock, [LATEST])
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_MEMBERS: [], CONF_CLOSE_MARGIN: 1}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.eduskunta_close_vote").state == "on"  # 0 < 1
    from homeassistant.helpers import device_registry as dr

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [d.name for d in devices] == ["Eduskunta"]


async def test_card_is_served_and_registered(
    hass: HomeAssistant, hass_client, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    from custom_components.eduskunta.frontend import CARD_URL, card_version

    class Urls(set):
        """Stands in for the frontend's URL manager (the frontend isn't loaded in tests)."""

    hass.data[DATA_EXTRA_MODULE_URL] = Urls()
    mock_api(aioclient_mock, [LATEST])
    await _setup(hass)
    assert f"{CARD_URL}?v={card_version()}" in hass.data[DATA_EXTRA_MODULE_URL]
    client = await hass_client()
    resp = await client.get(CARD_URL)
    assert resp.status == 200
    card = await resp.text()
    assert "eduskunta-member-card" in card
    # Every picture the card asks for is served.
    keys = json.loads(re.search(r"const PICTURES = (\[.*?\]);", card)[1])
    assert len(keys) == 11
    for key in keys:
        resp = await client.get(f"/eduskunta/pictures/{key}.webp")
        assert resp.status == 200, key
        assert resp.content_type == "image/webp"


async def test_diagnostics(
    hass: HomeAssistant, frozen, aioclient_mock: AiohttpClientMocker
) -> None:
    from custom_components.eduskunta.diagnostics import async_get_config_entry_diagnostics

    mock_api(aioclient_mock, [LATEST, OLDER], live=0)
    entry = await _setup(hass, notify_services=["notify.mobile_app_jukkas_phone"])
    diag = await async_get_config_entry_diagnostics(hass, entry)

    assert diag["entry"]["options"]["notify_services"] == "**REDACTED**"
    assert diag["entry"]["options"]["members"] == "**REDACTED**"
    assert diag["entry"]["followed_members"] == 1
    assert "1432" not in json.dumps(diag)
    entry.runtime_data.last_exception = ValueError("GET kansanedustajat/1432: HTTP 500")
    assert "1432" not in json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert diag["coordinator"]["last_update_success"] is True
    assert diag["data"]["votes"] == 2
    assert diag["data"]["broadcasts_live"] == 1
    assert "jukkas_phone" not in json.dumps(diag)


@pytest.mark.parametrize("save_pending", [False, True])
async def test_removing_entry_deletes_history(
    hass: HomeAssistant,
    frozen,
    aioclient_mock: AiohttpClientMocker,
    hass_storage,
    save_pending: bool,
) -> None:
    mock_api(aioclient_mock, [LATEST, OLDER])
    entry = await _setup(hass)
    key = f"{DOMAIN}.{entry.entry_id}"
    if not save_pending:
        frozen.tick(timedelta(seconds=31))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert key in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    # Any timer left behind would write the file again.
    frozen.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert key not in hass_storage
