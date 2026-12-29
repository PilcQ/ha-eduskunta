"""Tests for the API client's request handling."""

from __future__ import annotations

from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.eduskunta.api import EduskuntaClient, EduskuntaError

BASE = "https://api.example.test"
URL = f"{BASE}/reference-data/kansanedustajat"
MEMBERS_JSON = '[{"tunnus": "1", "nimi": "Anna", "sukunimi": "Aalto", "aktiivinen": true}]'


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    """Retry without waiting."""
    monkeypatch.setattr("custom_components.eduskunta.api.RETRY_DELAY", 0)


def mock_answers(aioclient_mock, *answers: tuple[int, str]) -> None:
    """Answer successive requests with the given (status, body) pairs."""
    queue = iter(answers)

    async def answer(method, url, data):
        status, body = next(queue)
        return AiohttpClientMockResponse(method, url, status=status, text=body)

    aioclient_mock.get(URL, side_effect=answer)


async def test_retry_after_client_error_returns_parsed_json(hass, aioclient_mock) -> None:
    """A 4xx answer with a body must not turn the successful retry into raw text."""
    mock_answers(aioclient_mock, (400, "Bad request"), (200, MEMBERS_JSON))
    client = EduskuntaClient(async_get_clientsession(hass), BASE)

    assert await client.async_active_members() == [
        {"id": "1", "first_name": "Anna", "last_name": "Aalto"}
    ]
    assert aioclient_mock.call_count == 2


async def test_retry_after_client_error_keeps_text_mode(hass, aioclient_mock) -> None:
    """A caller that asked for text still gets text after a retry."""
    mock_answers(aioclient_mock, (400, "Bad request"), (200, "<p>ok</p>"))
    client = EduskuntaClient(async_get_clientsession(hass), BASE)

    assert await client._request("GET", "reference-data/kansanedustajat", text=True) == "<p>ok</p>"


async def test_repeated_client_error_reports_body(hass, aioclient_mock) -> None:
    """Two 4xx answers raise EduskuntaError with the status and the error body."""
    mock_answers(aioclient_mock, (400, "Bad request"), (400, "Bad request"))
    client = EduskuntaClient(async_get_clientsession(hass), BASE)

    with pytest.raises(EduskuntaError, match="HTTP 400 Bad request"):
        await client.async_active_members()
