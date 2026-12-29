"""Diagnostics for the Eduskunta integration."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .broadcast import LIVE
from .const import CONF_MEMBERS, CONF_NOTIFY_SERVICES
from .coordinator import EduskuntaConfigEntry

# Notify service names usually carry the user's phone or person name, and the
# followed members can show the user's political interests.
TO_REDACT = {CONF_NOTIFY_SERVICES, CONF_MEMBERS}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EduskuntaConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (public parliament data only)."""
    coordinator = entry.runtime_data
    data = coordinator.data
    summary: dict[str, Any] = {}
    if data is not None:
        live = [b for b in data.broadcasts if b.get("state") == LIVE]
        summary = {
            "votes": len(data.votes),
            "latest_vote": data.votes[0].id if data.votes else None,
            "profiles": len(data.profiles),
            "term_start": data.term_start.isoformat(),
            "backfill_done": data.backfill_done,
            "sessions": len(data.sessions),
            "roll_calls": len(data.roll_calls),
            "funding_election": data.funding_election,
            "funding_found": sum(1 for v in data.funding.values() if v),
            "lobbying": sum(len(v) for v in data.lobbying.values()),
            "wikidata": len(data.wikidata),
            "speeches": len(data.speeches),
            "initiatives": len(data.initiatives),
            "meetings": len(data.meetings),
            "speakers": len(data.speakers),
            "broadcasts": len(data.broadcasts),
            "broadcasts_live": len(live),
            "live_session": data.live_session is not None,
        }
    error = None
    if coordinator.last_exception:
        # A failed request names its path, which can hold a member's number.
        error = re.sub(
            r"(kansanedustajat/)\d+", r"\1**REDACTED**", repr(coordinator.last_exception)
        )
    return {
        "entry": {
            "title": entry.title,
            "followed_members": len(entry.options.get(CONF_MEMBERS, [])),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": error,
            "update_interval": str(coordinator.update_interval),
            "ui_language": coordinator.ui_language,
        },
        "data": summary,
    }
