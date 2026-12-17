"""Tests for parsing the live broadcast page."""

from __future__ import annotations

import json

from custom_components.eduskunta.broadcast import (
    LIVE,
    RECORDING,
    UPCOMING,
    broadcast_url,
    parse_broadcasts,
    parse_stream_url,
    public,
)


def _event(eid: str, title: str, state: int, start: str, url: str) -> dict:
    return {
        "id": eid,
        "title": title,
        "state": state,
        "publishingDate": f"$D{start}",
        "urlName": url,
        "previewImg": f"/events/eduskunta/{eid}/images/x.jpg",
    }


def _compact(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def make_page(plenary_state: int = 0, hearing_state: int = 1) -> str:
    """A front page like verkkolahetys.eduskunta.fi renders it (payload in pieces)."""
    nav = {
        "id": "5c80dfc1febec3003eeb1e28",
        "name": "Eduskunta-kanava",
        "description": "",
        "events": "$undefined",
        "children": [{"id": "a" * 24, "name": "Täysistunnot", "events": "$undefined"}],
    }
    tree = {
        "id": "5c80dfc1febec3003eeb1e28",
        "name": "Eduskunta-kanava",
        "description": "",
        "events": [],
        "slug": "eduskunta-kanava",
        "children": [
            {
                "id": "5c80dfc1febec3003eeb1e29",
                "name": "Täysistunnot | Plenum ",
                "slug": "taysistunnot",
                "events": [
                    _event(
                        "6b23ebab6057a4d8d5ea5a2b",
                        "Täysistunto 18.12.2026 klo 10 | Plenum 18.12.2026 kl. 10",
                        3,
                        "2026-12-18T08:00:00.000Z",
                        "taysistunto-136-2026",
                    ),
                    _event(
                        "6b229a2e323ba33c9729948f",
                        "Täysistunto 17.12.2026 klo 10 | Plenum 17.12.2026 kl. 10",
                        plenary_state,
                        "2026-12-17T08:00:00.000Z",
                        "taysistunto-135-2026",
                    ),
                ],
            },
            {
                "id": "5c80dfc1febec3003eeb1e30",
                "name": "Valiokuntien tilaisuudet | Utskottens sammanträden",
                "slug": "valiokuntien-tilaisuudet",
                "events": [
                    _event(
                        "6a0000000000000000000001",
                        "Talousvaliokunnan julkinen kuuleminen 20.10.2026",
                        hearing_state,
                        "2026-10-20T09:00:00.000Z",
                        "talousvaliokunnan-julkinen-kuuleminen",
                    )
                ],
            },
        ],
    }
    payload = f'17:["$","$L36",null,{{"state":{{"queries":[{_compact(nav)},{_compact(tree)}]}}}}]'
    half = len(payload) // 2
    pushes = "".join(
        f"<script>self.__next_f.push([1,{json.dumps(part)}])</script>"
        for part in (payload[:half], payload[half:])
    )
    return f"<!DOCTYPE html><html><body>{pushes}</body></html>"


def test_parse_live_plenary() -> None:
    events = parse_broadcasts(make_page())
    assert [e["state"] for e in events] == [UPCOMING, LIVE, RECORDING]
    live = events[1]
    assert live["title"] == "Täysistunto 17.12.2026 klo 10"
    assert live["title_sv"] == "Plenum 17.12.2026 kl. 10"
    assert live["channel"] == "plenary"
    assert live["start"] == "2026-12-17T08:00:00+00:00"
    assert live["image"].startswith("https://cdn.videosync.fi/events/eduskunta/")
    assert broadcast_url(live, "fi") == (
        "https://verkkolahetys.eduskunta.fi/fi/taysistunnot/taysistunto-135-2026"
    )
    assert broadcast_url(live, "en").startswith("https://verkkolahetys.eduskunta.fi/fi/")
    assert public(live, "sv")["title"] == "Plenum 17.12.2026 kl. 10"
    assert public(live, "sv")["url"].startswith("https://verkkolahetys.eduskunta.fi/sv/")
    assert events[2]["channel"] == "committee"
    assert events[2]["title_sv"] == events[2]["title"]


def test_parse_nothing() -> None:
    assert parse_broadcasts("<html>Service unavailable</html>") == []
    assert parse_broadcasts('<script>self.__next_f.push([1,"broken"])</script>') == []


def make_event_page() -> str:
    """A watch page with the player's HLS address in the payload."""
    payload = _compact(
        {
            "liveChannel": {"id": "5bd6b88aceadec001ef9ae46"},
            "hlsUrl": "//eu-n-edk-streaming.videosync.fi/eduskunta_6/ngrp:stream1_all"
            "/playlist.m3u8",
            "dvrHlsUrl": "$undefined",
        }
    )
    return f"<html><script>self.__next_f.push([1,{json.dumps(payload)}])</script></html>"


def test_parse_stream_url() -> None:
    assert parse_stream_url(make_event_page()) == (
        "https://eu-n-edk-streaming.videosync.fi/eduskunta_6/ngrp:stream1_all/playlist.m3u8"
    )
    assert parse_stream_url("<html></html>") is None
