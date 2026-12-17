"""Tests for parsing the live broadcast page."""

from __future__ import annotations

import json

from custom_components.eduskunta.broadcast import (
    LIVE,
    RECORDING,
    UPCOMING,
    broadcast_url,
    parse_broadcasts,
    parse_live_session,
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


def make_event_page(speaker: str = "1432", ended: bool = False) -> str:
    """A watch page with the player's HLS address and the live session in the payload."""
    stream = _compact(
        {
            "liveChannel": {"id": "5bd6b88aceadec001ef9ae46"},
            "hlsUrl": "//eu-n-edk-streaming.videosync.fi/eduskunta_6/ngrp:stream1_all"
            "/playlist.m3u8",
        }
    )
    session = _compact(
        {
            "id": "6b229a2ee7ead6b9c09c0f71",
            "createdAt": "$D2026-12-16T14:03:26.427Z",
            "event": "6b229a2e323ba33c9729948f",
            "plenum": {"topics": {"number": 135}},
            "sessionEnded": "$undefined",
            "speakerRequests": [{"personNumber": 563}],
            "speakers": [
                {
                    "endTime": 41986,
                    "firstName": "Lauri",
                    "lastName": "Lyly",
                    "ministeriys": {"fi": "", "sv": ""},
                    "party": {"fi": "sd", "sv": "sd"},
                    "personNumber": 1511,
                    "timeStamp": "$D2026-12-17T19:34:27.632Z",
                    "topicId": "3.3",
                },
                {
                    "endTime": 42100 if ended else "$undefined",
                    "firstName": "Marko",
                    "lastName": "Kilpi",
                    "ministeriys": {"fi": "", "sv": ""},
                    "party": {"fi": "kok", "sv": "saml"},
                    "personNumber": int(speaker),
                    "timeStamp": "$D2026-12-17T19:39:52.809Z",
                    "topicId": "3.3",
                },
            ],
            "topics": [
                {
                    "topicId": "3.3",
                    "content": {"kasittelyvaiheNimi": {"fi": "Ainoa käsittely", "sv": "Enda"}},
                    "title": {
                        "fi": "Pääluokka 32 Työ- ja elinkeinoministeriön hallinnonala",
                        "sv": "Huvudtitel 32",
                    },
                }
            ],
        }
    )
    pushes = "".join(
        f"<script>self.__next_f.push([1,{json.dumps(part)}])</script>"
        for part in (stream, f'1a:{{"state":{{"data":{session}}}}}')
    )
    return f"<html>{pushes}</html>"


def test_parse_stream_url() -> None:
    assert parse_stream_url(make_event_page()) == (
        "https://eu-n-edk-streaming.videosync.fi/eduskunta_6/ngrp:stream1_all/playlist.m3u8"
    )
    assert parse_stream_url("<html></html>") is None


def test_parse_live_session() -> None:
    session = parse_live_session(make_event_page())
    assert session["speaker"]["name"] == "Marko Kilpi"
    assert session["speaker"]["member_id"] == "1432"
    assert session["speaker"]["party"] == "kok"
    assert session["speaker"]["minister"] is None
    assert session["speaker"]["photo_url"].endswith("/memberImages/1432/jpg")
    assert session["speaker"]["started"] == "2026-12-17T19:39:52.809000+00:00"
    assert session["topic"]["title"].startswith("Pääluokka 32")
    assert session["topic"]["stage"] == "Ainoa käsittely"
    assert session["speeches"] == 2
    assert session["requests"] == 1
    assert parse_live_session(make_event_page(), "sv")["speaker"]["party"] == "saml"
    assert parse_live_session(make_event_page(ended=True))["speaker"] is None
    assert parse_live_session("<html></html>") is None
