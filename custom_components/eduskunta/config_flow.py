"""Config flow for the Eduskunta integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .api import EduskuntaClient, EduskuntaError
from .const import (
    CONF_CLOSE_MARGIN,
    CONF_MEMBERS,
    CONF_NOTIFY_EVENTS,
    CONF_NOTIFY_SERVICES,
    DEFAULT_CLOSE_MARGIN,
    DOMAIN,
    NAME,
)
from .coordinator import EduskuntaConfigEntry
from .notifications import NOTIFY_KINDS


async def _member_options(flow: ConfigFlow | OptionsFlow) -> list[SelectOptionDict]:
    client = EduskuntaClient(async_get_clientsession(flow.hass))
    members = await client.async_active_members()
    return [
        SelectOptionDict(value=m["id"], label=f"{m['last_name']} {m['first_name']}")
        for m in members
    ]


def _notify_services(flow: ConfigFlow | OptionsFlow) -> list[str]:
    """Notify services such as mobile_app_phone (the generic send_message excluded)."""
    services = flow.hass.services.async_services_for_domain("notify")
    return sorted(s for s in services if s not in ("send_message", "persistent_notification"))


def _schema(
    options: list[SelectOptionDict],
    members: list[str],
    margin: int,
    notify: tuple[list[str], list[str], list[str]] | None = None,
) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if notify is not None:
        available, services, kinds = notify
        fields = {
            vol.Optional(CONF_NOTIFY_SERVICES, default=services): SelectSelector(
                SelectSelectorConfig(
                    options=sorted({*available, *services}),
                    multiple=True,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(CONF_NOTIFY_EVENTS, default=kinds): SelectSelector(
                SelectSelectorConfig(
                    options=list(NOTIFY_KINDS),
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key=CONF_NOTIFY_EVENTS,
                )
            ),
        }
    return vol.Schema(
        {
            vol.Optional(CONF_MEMBERS, default=members): SelectSelector(
                SelectSelectorConfig(
                    options=options, multiple=True, mode=SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Required(CONF_CLOSE_MARGIN, default=margin): NumberSelector(
                NumberSelectorConfig(min=1, max=100, step=1, mode=NumberSelectorMode.BOX)
            ),
            **fields,
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_MEMBERS: [str(m) for m in user_input.get(CONF_MEMBERS, [])],
        CONF_CLOSE_MARGIN: int(user_input.get(CONF_CLOSE_MARGIN, DEFAULT_CLOSE_MARGIN)),
        CONF_NOTIFY_SERVICES: [
            str(s).removeprefix("notify.") for s in user_input.get(CONF_NOTIFY_SERVICES, [])
        ],
        CONF_NOTIFY_EVENTS: [
            k for k in user_input.get(CONF_NOTIFY_EVENTS, []) if k in NOTIFY_KINDS
        ],
    }


class EduskuntaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick the members of parliament to follow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=_clean(user_input))
        try:
            options = await _member_options(self)
        except EduskuntaError:
            return self.async_abort(reason="cannot_connect")
        return self.async_show_form(
            step_id="user", data_schema=_schema(options, [], DEFAULT_CLOSE_MARGIN)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: EduskuntaConfigEntry) -> OptionsFlow:
        return EduskuntaOptionsFlow()


class EduskuntaOptionsFlow(OptionsFlow):
    """Change the followed members, the close-vote threshold and notifications."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_clean(user_input))
        try:
            options = await _member_options(self)
        except EduskuntaError:
            return self.async_abort(reason="cannot_connect")
        current = self.config_entry.options
        known = {o["value"] for o in options}
        # Keep members who have left parliament selectable, so they aren't dropped silently.
        for person in current.get(CONF_MEMBERS, []):
            if person not in known:
                options.append(SelectOptionDict(value=person, label=person))
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(
                options,
                list(current.get(CONF_MEMBERS, [])),
                int(current.get(CONF_CLOSE_MARGIN, DEFAULT_CLOSE_MARGIN)),
                (
                    _notify_services(self),
                    list(current.get(CONF_NOTIFY_SERVICES, [])),
                    list(current.get(CONF_NOTIFY_EVENTS, [])),
                ),
            ),
        )
