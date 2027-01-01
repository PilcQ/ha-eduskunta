"""Slow, hanging and failing services must not hold up Home Assistant or the votes."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.eduskunta.api import EduskuntaClient, EduskuntaError
from custom_components.eduskunta.broadcast import BROADCAST_PAGE
from custom_components.eduskunta.const import (
    API_BASE,
    CONF_CLOSE_MARGIN,
    CONF_MEMBERS,
    DOMAIN,
    EVENT_NEW_VOTE,
)

from .conftest import make_vote
from .test_broadcast import make_event_page
from .test_init import (
    COUNT,
    LATEST,
    OLDER,
    SEARCH,
    _setup,
    fast,  # noqa: F401
    frozen,  # noqa: F401
    mock_api,
)

URL = f"{API_BASE}/reference-data/kansanedustajat"
WATCH_PAGE = "https://verkkolahetys.eduskunta.fi/fi/taysistunnot/taysistunto-135-2026"


async def _hang(method, url, data):
    await asyncio.Event().wait()


def _vote_checks(aioclient_mock) -> int:
    return sum(
        1
        for method, url, body, _ in aioclient_mock.mock_calls
        if method.upper() == "POST" and str(url) == SEARCH and body["category"] == "aanestys"
    )


async def test_hanging_services_do_not_block_setup_or_unload(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
) -> None:
    """The entry loads from the votes alone, and unloading cancels what still hangs."""
    aioclient_mock.get(BROADCAST_PAGE, side_effect=_hang)
    aioclient_mock.post(COUNT, side_effect=_hang)
    mock_api(aioclient_mock, [LATEST, OLDER])
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={CONF_MEMBERS: ["1432"], CONF_CLOSE_MARGIN: 10},
        unique_id=DOMAIN,
    )
    entry.add_to_hass(hass)
    async with asyncio.timeout(5):
        assert await hass.config_entries.async_setup(entry.entry_id)
    assert hass.states.get("sensor.eduskunta_latest_vote").state == "3–3"
    assert hass.states.get("sensor.marko_kilpi_latest_vote").state == "no"
    coordinator = entry.runtime_data
    assert {"broadcasts", "details"} <= coordinator._jobs

    # The next update is not held up either, and doesn't start the same jobs twice.
    checks = _vote_checks(aioclient_mock)
    async with asyncio.timeout(5):
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert _vote_checks(aioclient_mock) > checks

    async with asyncio.timeout(5):
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert coordinator._jobs == set()
    assert coordinator._live_unsub is None


async def test_live_session_does_not_postpone_vote_checks(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
) -> None:
    """The speaker changes at every live check; the votes are still checked on time."""
    minute = 0

    async def watch_page(method, url, data):
        nonlocal minute
        minute += 1
        page = make_event_page().replace("19:39:52", f"19:{minute:02}:00")
        return AiohttpClientMockResponse(method, url, text=page)

    aioclient_mock.get(WATCH_PAGE, side_effect=watch_page)
    mock_api(aioclient_mock, [OLDER], live=0)
    await _setup(hass)
    checks = _vote_checks(aioclient_mock)
    for _ in range(15):  # 11.5 minutes
        frozen.tick(timedelta(seconds=46))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert minute > 10
    assert _vote_checks(aioclient_mock) > checks


async def test_other_failures_do_not_lose_vote_events(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
) -> None:
    """A new vote is announced even when the rest of the update fails."""
    mock_api(aioclient_mock, [OLDER])
    await _setup(hass)
    events = async_capture_events(hass, EVENT_NEW_VOTE)
    aioclient_mock.clear_requests()
    aioclient_mock.post(COUNT, status=500)
    aioclient_mock.get(f"{API_BASE}/kansanedustajat/1432", status=500)
    aioclient_mock.get(BROADCAST_PAGE, exc=TimeoutError())
    mock_api(aioclient_mock, [LATEST, OLDER])
    frozen.tick(timedelta(hours=13))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [e.data["vote_id"] for e in events] == ["2026-133-41"]
    # Old data stays.
    assert hass.states.get("sensor.marko_kilpi_attendance_electoral_term").state == "75.0"
    assert hass.states.get("sensor.marko_kilpi_parliamentary_group").state != "unavailable"


@pytest.mark.parametrize("answer", [{"status": 503}, {"text": "<html>"}, {"exc": TimeoutError()}])
async def test_old_data_stays_when_votes_fail(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
    answer,
) -> None:
    mock_api(aioclient_mock, [LATEST, OLDER])
    await _setup(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.post(SEARCH, **answer)
    aioclient_mock.get(BROADCAST_PAGE, status=503)
    frozen.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.eduskunta_latest_vote").state == "3–3"
    # Only the votes (once more after a quick failure) and the broadcast page were asked.
    assert aioclient_mock.call_count <= 3


@pytest.mark.parametrize(
    ("answer", "calls"),
    [
        ({"exc": TimeoutError()}, 1),
        ({"exc": aiohttp.SocketTimeoutError()}, 1),
        ({"status": 429}, 1),
        ({"status": 503}, 2),
        ({"exc": aiohttp.ServerDisconnectedError()}, 2),
        ({"text": "<html>not json"}, 2),
    ],
)
async def test_retries_are_bounded(hass, aioclient_mock, answer, calls) -> None:
    aioclient_mock.get(URL, **answer)
    client = EduskuntaClient(async_get_clientsession(hass))
    with pytest.raises(EduskuntaError, match=r".+"):
        await client.async_active_members()
    assert aioclient_mock.call_count == calls


async def test_history_download_continues_where_it_stopped(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
) -> None:
    mock_api(aioclient_mock, [OLDER])
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    coordinator._backfill_done = False
    coordinator._backfill_at = None
    starts: list[tuple[int, int]] = []
    fail = True

    async def votes(*, year, start=0, count=25):
        starts.append((year, start))
        if start == 50 and fail:
            raise EduskuntaError("down")
        return [make_vote(100, start + 1, {"1432": "yes"})], 75 if year == 2026 else 0

    coordinator.client.async_votes = votes
    assert await coordinator._async_backfill() is False
    fail = False
    assert await coordinator._async_backfill() is True
    assert starts == [(2026, 0), (2026, 25), (2026, 50), (2026, 50), (2025, 0)]


async def test_history_is_written_only_when_changed(
    hass,
    frozen,  # noqa: F811
    aioclient_mock,
    hass_storage,
) -> None:
    mock_api(aioclient_mock, [OLDER])
    entry = await _setup(hass)
    key = f"{DOMAIN}.{entry.entry_id}"

    async def pass_time() -> None:
        for delta in (timedelta(minutes=11), timedelta(seconds=31)):
            frozen.tick(delta)
            async_fire_time_changed(hass)
            await hass.async_block_till_done(wait_background_tasks=True)

    await pass_time()
    assert len(hass_storage.pop(key)["data"]["votes"]) == 1
    await pass_time()
    assert key not in hass_storage

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock, [LATEST, OLDER])
    await pass_time()
    assert len(hass_storage[key]["data"]["votes"]) == 2
