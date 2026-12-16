"""Base entities for the Eduskunta integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, NAME
from .coordinator import EduskuntaCoordinator

CHAMBER = "chamber"


class EduskuntaEntity(CoordinatorEntity[EduskuntaCoordinator]):
    """An entity of the whole chamber or of one member."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: EduskuntaCoordinator, key: str, person: str | None) -> None:
        super().__init__(coordinator)
        self.person = person
        self._attr_translation_key = key
        owner = person or CHAMBER
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{owner}_{key}"
        if person is None:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, CHAMBER)},
                name=NAME,
                manufacturer="Eduskunta – Riksdagen",
                model="Täysistunto",
                entry_type=DeviceEntryType.SERVICE,
                configuration_url="https://www.eduskunta.fi/",
            )
        else:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, person)},
                name=coordinator.member_name(person),
                manufacturer="Eduskunta – Riksdagen",
                model="Kansanedustaja",
                entry_type=DeviceEntryType.SERVICE,
                configuration_url=f"https://www.eduskunta.fi/FI/kansanedustajat/Sivut/{person}.aspx",
            )
