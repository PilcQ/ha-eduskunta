"""Binary sensors for the Eduskunta integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .broadcast import LIVE, RECORDING, UPCOMING, public
from .const import ABSENT
from .coordinator import EduskuntaConfigEntry, EduskuntaCoordinator, EduskuntaData
from .entity import EduskuntaEntity
from .model import VoteSummary
from .sensor import session_attributes, vote_attributes

# Read-only entities backed by one coordinator.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EduskuntaBinaryDescription(BinarySensorEntityDescription):
    """Describes an Eduskunta binary sensor."""

    value_fn: Callable[[EduskuntaCoordinator, EduskuntaData, str | None], bool | None]
    attrs_fn: Callable[[EduskuntaCoordinator, EduskuntaData, str | None], dict[str, Any]]


def _member_vote(d: EduskuntaData, person: str | None) -> VoteSummary | None:
    return next((v for v in d.votes if person in v.ballots), None)


def _close(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> bool | None:
    return d.latest.margin < c.close_margin if d.latest else None


def _close_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    if d.latest is None:
        return {"threshold": c.close_margin}
    return {
        **vote_attributes(c, d.latest),
        "result": d.latest.result,
        "margin": d.latest.margin,
        "threshold": c.close_margin,
    }


def _present(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> bool | None:
    vote = _member_vote(d, person)
    return vote.ballots[person] != ABSENT if vote and person else None


def _deviated(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> bool | None:
    vote = _member_vote(d, person)
    return bool(vote.deviated(person)) if vote and person else None


def _vote_attrs(c: EduskuntaCoordinator, d: EduskuntaData, person: str | None) -> dict[str, Any]:
    vote = _member_vote(d, person)
    if vote is None or person is None:
        return {}
    group = vote.groups.get(person)
    return {
        **vote_attributes(c, vote),
        "ballot": vote.ballots[person],
        "group": group,
        "group_majority": vote.majority().get(group) if group else None,
    }


def _on_break(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> bool | None:
    return d.session.on_break if d.session else None


def _break_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    return session_attributes(d)


def _live(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> bool | None:
    if not d.broadcasts:
        return None
    return any(e["state"] == LIVE for e in d.broadcasts)


def _live_attrs(c: EduskuntaCoordinator, d: EduskuntaData, _: str | None) -> dict[str, Any]:
    lang = c.ui_language
    live = [public(e, lang) for e in d.broadcasts if e["state"] == LIVE]
    upcoming = sorted(
        (e for e in d.broadcasts if e["state"] == UPCOMING and e["start"]),
        key=lambda e: e["start"],
    )
    attrs: dict[str, Any] = {}
    if live:
        attrs.update(live[0])
    attrs["live"] = live
    attrs["next"] = public(upcoming[0], lang) if upcoming else None
    recording = next(
        (e for e in d.broadcasts if e["state"] == RECORDING and e["channel"] == "plenary"), None
    )
    attrs["latest_recording"] = public(recording, lang) if recording else None
    session = d.live_session if live else None
    attrs["current_speaker"] = (session or {}).get("speaker")
    attrs["current_item"] = (session or {}).get("topic")
    return attrs


CHAMBER_BINARY: tuple[EduskuntaBinaryDescription, ...] = (
    EduskuntaBinaryDescription(key="close_vote", value_fn=_close, attrs_fn=_close_attrs),
    EduskuntaBinaryDescription(key="session_break", value_fn=_on_break, attrs_fn=_break_attrs),
    EduskuntaBinaryDescription(key="live_broadcast", value_fn=_live, attrs_fn=_live_attrs),
)

MEMBER_BINARY: tuple[EduskuntaBinaryDescription, ...] = (
    EduskuntaBinaryDescription(key="present", value_fn=_present, attrs_fn=_vote_attrs),
    EduskuntaBinaryDescription(key="deviated", value_fn=_deviated, attrs_fn=_vote_attrs),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EduskuntaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities = [EduskuntaBinarySensor(coordinator, d, None) for d in CHAMBER_BINARY]
    for person in coordinator.members:
        entities += [EduskuntaBinarySensor(coordinator, d, person) for d in MEMBER_BINARY]
    async_add_entities(entities)


class EduskuntaBinarySensor(EduskuntaEntity, BinarySensorEntity):
    """A chamber or member binary sensor."""

    entity_description: EduskuntaBinaryDescription

    def __init__(
        self,
        coordinator: EduskuntaCoordinator,
        description: EduskuntaBinaryDescription,
        person: str | None,
    ) -> None:
        super().__init__(coordinator, description.key, person)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(
            self.coordinator, self.coordinator.data, self.person
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.attrs_fn(
            self.coordinator, self.coordinator.data, self.person
        )
