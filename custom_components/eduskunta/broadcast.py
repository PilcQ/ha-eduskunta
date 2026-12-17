"""Live broadcasts of Parliament (verkkolahetys.eduskunta.fi).

The site has no public API. Its front page is rendered on the server and carries the
event list of every channel (plenary sessions, public committee hearings, seminars,
press conferences) inside the React Server Components payload, as JSON strings passed
to ``self.__next_f.push``. Each event has a ``state``: 0 live, 3 upcoming, 1 recording.
"""

from __future__ import annotations

from datetime import datetime
import json
import re
from typing import Any

BROADCAST_SITE = "https://verkkolahetys.eduskunta.fi"
BROADCAST_PAGE = f"{BROADCAST_SITE}/fi"
IMAGE_BASE = "https://cdn.videosync.fi"

LIVE = "live"
UPCOMING = "upcoming"
RECORDING = "recording"
STATES = {0: LIVE, 3: UPCOMING, 1: RECORDING}

# Channel slugs on the site, mapped to the keys the integration uses.
CHANNELS = {
    "taysistunnot": "plenary",
    "valiokuntien-tilaisuudet": "committee",
    "seminaarit": "seminar",
    "tiedotustilaisuudet": "press",
    "esittelyvideot": "video",
    "eduskuntaryhmat": "group",
}

_PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', re.S)
_ROOT = re.compile(r'\{"id":"[0-9a-f]{24}","name":"Eduskunta-kanava"')


def _payload(page: str) -> str:
    """The decoded server components payload of a page."""
    parts = []
    for match in _PUSH.finditer(page):
        try:
            parts.append(json.loads(match.group(1)))
        except ValueError:
            continue
    return "".join(parts)


def _split_title(title: str) -> tuple[str, str]:
    """'Täysistunto … | Plenum …' -> (Finnish, Swedish)."""
    fi, _, sv = (title or "").partition(" | ")
    return fi.strip(), (sv.strip() or fi.strip())


def _start(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.removeprefix("$D")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return None


def parse_broadcasts(page: str) -> list[dict[str, Any]]:
    """All events listed on the front page, newest start first."""
    payload = _payload(page)
    decoder = json.JSONDecoder()
    events: dict[str, dict[str, Any]] = {}
    for root in _ROOT.finditer(payload):
        try:
            tree, _ = decoder.raw_decode(payload, root.start())
        except ValueError:
            continue
        for channel in tree.get("children") or []:
            slug = channel.get("slug") or ""
            if not isinstance(channel.get("events"), list):
                continue
            for event in channel["events"]:
                state = STATES.get(event.get("state"))
                url_name = event.get("urlName")
                if state is None or not url_name or event.get("id") in events:
                    continue
                fi, sv = _split_title(event.get("title") or "")
                image = event.get("previewImg") or None
                events[event["id"]] = {
                    "id": event["id"],
                    "title": fi,
                    "title_sv": sv,
                    "channel": CHANNELS.get(slug, slug),
                    "state": state,
                    "start": _start(event.get("publishingDate")),
                    "path": f"{slug}/{url_name}",
                    "image": f"{IMAGE_BASE}{image}" if image and image.startswith("/") else image,
                }
    return sorted(events.values(), key=lambda e: e["start"] or "", reverse=True)


_HLS = re.compile(r'"hlsUrl":"((?:https:)?//[^"]+\.m3u8)"')


def parse_stream_url(page: str) -> str | None:
    """The HLS playlist of an event, from its watch page."""
    match = _HLS.search(_payload(page))
    if not match:
        return None
    url = match.group(1)
    return f"https:{url}" if url.startswith("//") else url


def broadcast_url(event: dict[str, Any], language: str) -> str:
    """Watch page of an event; the site has Finnish and Swedish versions."""
    lang = "sv" if language == "sv" else "fi"
    return f"{BROADCAST_SITE}/{lang}/{event['path']}"


def public(event: dict[str, Any], language: str) -> dict[str, Any]:
    """An event as shown in attributes, in the user's language."""
    return {
        "title": event["title_sv"] if language == "sv" else event["title"],
        "channel": event["channel"],
        "start": event["start"],
        "url": broadcast_url(event, language),
        "image": event["image"],
        "stream_url": event.get("stream_url"),
    }
