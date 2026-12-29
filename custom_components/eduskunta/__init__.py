"""The Eduskunta integration: follow Finnish members of parliament and plenary votes."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from .const import (
    CONF_NOTIFY_EVENTS,
    CONF_NOTIFY_SERVICES,
    DOMAIN,
    STORAGE_VERSION,
)
from .coordinator import EduskuntaConfigEntry, EduskuntaCoordinator
from .entity import CHAMBER
from .frontend import async_register_card
from .notifications import async_setup_notifications

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: EduskuntaConfigEntry) -> bool:
    """Set up Eduskunta from a config entry."""
    await async_register_card(hass)
    coordinator = EduskuntaCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Newer Home Assistant versions do not always shut the coordinator down on unload.
    entry.async_on_unload(coordinator.stop_live_polling)
    _remove_unfollowed_devices(hass, entry, coordinator.members)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for unsubscribe in async_setup_notifications(
        hass,
        list(entry.options.get(CONF_NOTIFY_SERVICES, [])),
        list(entry.options.get(CONF_NOTIFY_EVENTS, [])),
        coordinator.ui_language,
    ):
        entry.async_on_unload(unsubscribe)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


def _remove_unfollowed_devices(
    hass: HomeAssistant, entry: EduskuntaConfigEntry, members: list[str]
) -> None:
    """Drop devices of members who are no longer followed."""
    registry = dr.async_get(hass)
    keep = {CHAMBER, *members}
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        ids = {i[1] for i in device.identifiers if i[0] == DOMAIN}
        if ids and not ids & keep:
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


async def _async_reload(hass: HomeAssistant, entry: EduskuntaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EduskuntaConfigEntry) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        # Writes a waiting save now, so it cannot recreate the file after a removal.
        await entry.runtime_data.async_shutdown()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: EduskuntaConfigEntry) -> None:
    """Delete the stored history when the entry is removed."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
