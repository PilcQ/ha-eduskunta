"""Diagnostics for the Eduskunta integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .broadcast import LIVE
from .const import CONF_NOTIFY_SERVICES
from .coordinator import EduskuntaConfigEntry

# Notify service names usually carry the user's phone or person name.
TO_REDACT = {CONF_NOTIFY_SERVICES}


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
            "profiles": sorted(data.profiles),
            "term_start": data.term_start.isoformat(),
            "backfill_done": data.backfill_done,
            "sessions": len(data.sessions),
            "roll_calls": len(data.roll_calls),
            "funding_election": data.funding_election,
            "funding_found": sorted(k for k, v in data.funding.items() if v),
            "lobbying": {k: len(v) for k, v in data.lobbying.items()},
            "wikidata": sorted(data.wikidata),
            "speeches": sorted(data.speeches),
            "initiatives": sorted(data.initiatives),
            "meetings": len(data.meetings),
            "speakers": len(data.speakers),
            "broadcasts": len(data.broadcasts),
            "broadcasts_live": len(live),
            "live_session": data.live_session is not None,
        }
    return {
        "entry": {
            "title": entry.title,
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception)
            if coordinator.last_exception
            else None,
            "update_interval": str(coordinator.update_interval),
            "ui_language": coordinator.ui_language,
        },
        "data": summary,
    }
