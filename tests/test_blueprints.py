"""The shipped automation blueprints are valid and filter members correctly."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    PLATFORM_SCHEMA,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.template import Template
from homeassistant.util.yaml import load_yaml
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

BLUEPRINTS = sorted(
    (Path(__file__).parent.parent / "blueprints" / "automation" / "eduskunta").glob("*.yaml")
)


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda p: p.stem)
async def test_blueprint_is_valid(hass: HomeAssistant, path: Path) -> None:
    blueprint = Blueprint(
        load_yaml(path), expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA
    )
    assert blueprint.metadata["source_url"].endswith(
        f"/blueprints/automation/eduskunta/{path.name}"
    )
    inputs = {"notify_device": "abc123"}
    config = BlueprintInputs(blueprint, {"use_blueprint": {"path": path.name, "input": inputs}})
    config.validate()
    automation = config.async_substitute()
    # Static check of triggers, conditions and actions (device actions are resolved by HA).
    validated = PLATFORM_SCHEMA(dict(automation))
    assert validated["actions"][0]["domain"] == "mobile_app"


async def test_member_filter_template(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="eduskunta")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("eduskunta", "1432")}, name="Marko Kilpi"
    )
    blueprint = load_yaml(BLUEPRINTS[0].parent / "mp_vote.yaml")
    source = str(blueprint["variables"]["member_ids"])
    for members, expected in (([device.id], ["1432"]), ([], []), (device.id, ["1432"])):
        result = Template(source, hass).async_render({"members": members})
        assert result == expected
