"""Built-in notifications: send the integration's own events to notify services.

The user picks notify services (for example ``mobile_app_phone``) and kinds of events in
the options. No automation is needed; the blueprints remain for anyone who wants more.
"""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback

from .const import (
    EVENT_BROADCAST_STARTED,
    EVENT_MEMBER_INITIATIVE,
    EVENT_MEMBER_SPEAKING,
    EVENT_MEMBER_SPEECH,
    EVENT_MEMBER_VOTE,
    EVENT_NEW_VOTE,
)

_LOGGER = logging.getLogger(__name__)

NOTIFY_VOTE = "vote"
NOTIFY_DEVIATION = "deviation"
NOTIFY_CLOSE_VOTE = "close_vote"
NOTIFY_SPEECH = "speech"
NOTIFY_SPEAKING = "speaking"
NOTIFY_INITIATIVE = "initiative"
NOTIFY_BROADCAST = "broadcast"
NOTIFY_KINDS = (
    NOTIFY_VOTE,
    NOTIFY_DEVIATION,
    NOTIFY_CLOSE_VOTE,
    NOTIFY_SPEAKING,
    NOTIFY_SPEECH,
    NOTIFY_INITIATIVE,
    NOTIFY_BROADCAST,
)

TEXT: dict[str, dict[str, str]] = {
    "fi": {
        "voted": "{member} äänesti {ballot}",
        "result": "Tulos {result}, {outcome}.",
        "passed": "hyväksyttiin",
        "rejected": "hylättiin",
        "absent": "Ei ollut paikalla.",
        "against": "Äänesti RYHMÄNSÄ LINJAA VASTAAN ({group}: {majority}).",
        "with": "Äänesti ryhmänsä linjan mukaan ({group}).",
        "close": "Tiukka äänestys {result}",
        "speech": "{member} puhui: {type}",
        "speaking": "{member} puhuu nyt suorassa lähetyksessä",
        "initiative": "{member}: {type}",
        "live": "Eduskunta suorana",
        "watch": "Katso: {url}",
    },
    "sv": {
        "voted": "{member} röstade {ballot}",
        "result": "Resultat {result}, {outcome}.",
        "passed": "godkändes",
        "rejected": "förkastades",
        "absent": "Var inte närvarande.",
        "against": "Röstade MOT GRUPPENS LINJE ({group}: {majority}).",
        "with": "Röstade enligt gruppens linje ({group}).",
        "close": "Jämn omröstning {result}",
        "speech": "{member} talade: {type}",
        "speaking": "{member} talar nu i direktsändningen",
        "initiative": "{member}: {type}",
        "live": "Riksdagen direkt",
        "watch": "Titta: {url}",
    },
    "en": {
        "voted": "{member} voted {ballot}",
        "result": "Result {result}, {outcome}.",
        "passed": "passed",
        "rejected": "rejected",
        "absent": "Was not present.",
        "against": "Voted AGAINST the group line ({group}: {majority}).",
        "with": "Followed the group line ({group}).",
        "close": "Close vote {result}",
        "speech": "{member} spoke: {type}",
        "speaking": "{member} is speaking now, live",
        "initiative": "{member}: {type}",
        "live": "Eduskunta live",
        "watch": "Watch: {url}",
    },
}


def _topic(d: dict[str, Any]) -> str:
    item = d.get("item") or d.get("title") or ""
    return f"{item} ({d['matter']})" if d.get("matter") else item


def compose(
    event_type: str, d: dict[str, Any], kinds: set[str], language: str
) -> tuple[str, str, str | None] | None:
    """(title, message, link) for an event, or None when that kind is not wanted."""
    tx = TEXT.get(language, TEXT["en"])
    if event_type == EVENT_MEMBER_VOTE:
        wanted = NOTIFY_VOTE in kinds or (NOTIFY_DEVIATION in kinds and d.get("deviated"))
        if not wanted:
            return None
        outcome = tx["passed"] if d.get("passed") else tx["rejected"]
        if not d.get("present"):
            line = tx["absent"]
        elif d.get("deviated"):
            line = tx["against"].format(
                group=d.get("group") or "", majority=d.get("group_majority_text") or ""
            )
        else:
            line = tx["with"].format(group=d.get("group") or "")
        message = " ".join(
            filter(
                None,
                [
                    f"{_topic(d)}.",
                    tx["result"].format(result=d.get("result") or "", outcome=outcome)
                    if d.get("result")
                    else "",
                    line,
                ],
            )
        )
        title = tx["voted"].format(member=d.get("member"), ballot=d.get("ballot_text") or "")
        return title, message, d.get("matter_url")
    if event_type == EVENT_NEW_VOTE:
        if NOTIFY_CLOSE_VOTE not in kinds or not d.get("close"):
            return None
        return tx["close"].format(result=d.get("result") or ""), _topic(d), None
    if event_type == EVENT_MEMBER_SPEAKING:
        if NOTIFY_SPEAKING not in kinds:
            return None
        url = d.get("url")
        message = d.get("topic") or ""
        if url:
            message = f"{message}\n{tx['watch'].format(url=url)}".strip()
        return tx["speaking"].format(member=d.get("member")), message, url
    if event_type == EVENT_MEMBER_SPEECH:
        if NOTIFY_SPEECH not in kinds:
            return None
        title = tx["speech"].format(member=d.get("member"), type=d.get("type") or "")
        message = f"{d.get('title') or ''}: {d.get('excerpt') or ''}".strip(": ")
        return title, message, d.get("matter_url")
    if event_type == EVENT_MEMBER_INITIATIVE:
        if NOTIFY_INITIATIVE not in kinds:
            return None
        title = tx["initiative"].format(member=d.get("member"), type=d.get("type_name") or "")
        return title, d.get("title") or "", d.get("url")
    if event_type == EVENT_BROADCAST_STARTED:
        if NOTIFY_BROADCAST not in kinds:
            return None
        url = d.get("url")
        message = d.get("title") or ""
        if url:
            message = f"{message}\n{tx['watch'].format(url=url)}"
        return tx["live"], message, url
    return None


def async_setup_notifications(
    hass: HomeAssistant, services: list[str], kinds: list[str], language: str
) -> list[Callable[[], None]]:
    """Listen to the integration's events and forward them; returns the unsubscribers."""
    if not services or not kinds:
        return []
    wanted = set(kinds)

    @callback
    def _forward(event: Event) -> None:
        composed = compose(event.event_type, dict(event.data), wanted, language)
        if composed is None:
            return
        title, message, url = composed
        data: dict[str, Any] = {"title": title, "message": message}
        if url:
            # url opens the link on iOS, clickAction on Android (Companion app).
            data["data"] = {"url": url, "clickAction": url}
        for service in services:
            name = service.removeprefix("notify.")
            if not hass.services.has_service("notify", name):
                _LOGGER.warning("Notify service notify.%s not found", name)
                continue
            hass.async_create_task(
                hass.services.async_call("notify", name, data, blocking=False),
                f"eduskunta notify {name}",
            )

    return [
        hass.bus.async_listen(event_type, _forward)
        for event_type in (
            EVENT_MEMBER_VOTE,
            EVENT_NEW_VOTE,
            EVENT_MEMBER_SPEAKING,
            EVENT_MEMBER_SPEECH,
            EVENT_MEMBER_INITIATIVE,
            EVENT_BROADCAST_STARTED,
        )
    ]
