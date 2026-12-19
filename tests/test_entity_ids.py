"""Entities from version 1.0.2 must keep working after an update.

If a test here fails, users lose their history, dashboards and automations.
Fix the integration, not the test.
"""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import FakeDolphin

# Recorded by running version 1.0.2 in Home Assistant: unique ID -> entity ID.
V1_0_2 = {
    "climate.ab12 cd": "climate.home_boiler",
    "dolphin.ab12_cd_electric_current": "sensor.ab12_cd_electric_current",
    "dolphin.ab12_cd_drop1": "switch.ab12_cd_drop1",
    "dolphin.ab12_cd_drop2": "switch.ab12_cd_drop2",
    "dolphin.ab12_cd_drop3": "switch.ab12_cd_drop3",
    "dolphin.ab12_cd_drop4": "switch.ab12_cd_drop4",
    "dolphin.ab12_cd_drop5": "switch.ab12_cd_drop5",
    "dolphin.ab12_cd_drop6": "switch.ab12_cd_drop6",
    "dolphin.ab12_cd_fixed_temperature": "switch.ab12_cd_fixed_temperature",
    "dolphin.ab12_cd_sabbath_mode": "switch.ab12_cd_sabbath_mode",
}
# Version 1.0.2 showed these too, except that it could pick "Electric current" as the
# name of the whole boiler, at random on every start. Shower switches had their
# temperature in the name until 2.0.0.
NAMES = {
    "climate.home_boiler": "Home boiler",
    "sensor.ab12_cd_electric_current": "Home boiler Electric current",
    "switch.ab12_cd_drop1": "Home boiler 1 Shower",
    "switch.ab12_cd_drop2": "Home boiler 2 Showers",
    "switch.ab12_cd_drop3": "Home boiler 3 Showers",
    "switch.ab12_cd_drop4": "Home boiler 4 Showers",
    "switch.ab12_cd_drop5": "Home boiler 5 Showers",
    "switch.ab12_cd_drop6": "Home boiler 6 Showers",
    "switch.ab12_cd_fixed_temperature": "Home boiler Fixed temperature",
    "switch.ab12_cd_sabbath_mode": "Home boiler Sabbath mode",
}
NEW = {
    "dolphin.ab12_cd_estimated_target_time": "sensor.ab12_cd_estimated_target_time",
    "AB12 CD": "water_heater.home_boiler",
}


def registered(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    """Return unique ID -> entity ID for the entry."""
    return {
        item.unique_id: item.entity_id
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    }


async def test_new_install(
    hass: HomeAssistant, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    """A new install gets the same IDs and names as before."""
    assert registered(hass, loaded) == V1_0_2 | NEW
    for entity_id, name in NAMES.items():
        assert hass.states.get(entity_id).attributes["friendly_name"] == name
    assert "wrong domain" not in caplog.text


async def test_update_from_1_0_2(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Existing entities are reused, including ones the user renamed."""
    existing = V1_0_2 | {
        "dolphin.ab12_cd_sabbath_mode": "switch.my_sabbath",
        "climate.ab12 cd": "climate.dud",
    }
    registry = er.async_get(hass)
    # The fixture has already added this one.
    registry.async_update_entity("climate.home_boiler", new_entity_id="climate.dud")
    for unique_id, entity_id in existing.items():
        domain, suggested = entity_id.split(".")
        registry.async_get_or_create(
            domain,
            "dolphin",
            unique_id,
            suggested_object_id=suggested,
            config_entry=entry,
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert registered(hass, entry) == existing | NEW
    assert hass.states.get("switch.my_sabbath").state == "off"
    assert hass.states.get("climate.dud").state == "off"


async def test_ids_survive_reload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Reloading does not create new entities."""
    before = registered(hass, loaded)
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    assert registered(hass, loaded) == before
