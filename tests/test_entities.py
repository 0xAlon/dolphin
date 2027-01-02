"""Tests for the climate, switch and sensor entities."""

from datetime import datetime
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import FIXED as FIXED_ON
from .conftest import FIXED_WARM, HEATING, IDLE, TIMEOUT, FakeDolphin
from .conftest import SABBATH as SABBATH_ON

CLIMATE = "climate.home_boiler"
WATER_HEATER = "water_heater.home_boiler"
SHOWER_2 = "switch.ab12_cd_drop2"
SHOWER_3 = "switch.ab12_cd_drop3"
SABBATH = "switch.ab12_cd_sabbath_mode"
FIXED = "switch.ab12_cd_fixed_temperature"
ESTIMATED = "sensor.ab12_cd_estimated_target_time"
CURRENT = "sensor.ab12_cd_electric_current"


async def call(hass: HomeAssistant, service: str, entity_id: str, **data: Any) -> None:
    """Call a service of the entity's domain."""
    await hass.services.async_call(
        entity_id.split(".")[0],
        service,
        {ATTR_ENTITY_ID: entity_id, **data},
        blocking=True,
    )
    await hass.async_block_till_done()


async def start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the entry."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def state(hass: HomeAssistant, entity_id: str) -> str:
    """Return the state of an entity."""
    return hass.states.get(entity_id).state


@pytest.mark.parametrize(
    ("boiler", "service", "data", "commands"),
    [
        ({}, "turn_on", {}, [("turnOnManually", 71)]),
        ({}, "set_hvac_mode", {"hvac_mode": "heat"}, [("turnOnManually", 71)]),
        ({}, "turn_off", {}, []),
        ({}, "set_hvac_mode", {"hvac_mode": "off"}, []),
        (HEATING, "turn_on", {}, []),
        (HEATING, "turn_off", {}, [("turnOffManually", None)]),
        (FIXED_WARM, "turn_off", {}, [("turnOffFixedTemperature", None)]),
        (
            FIXED_ON,
            "turn_off",
            {},
            [("turnOffManually", None), ("turnOffFixedTemperature", None)],
        ),
        ({}, "set_temperature", {"temperature": 55}, [("turnOnManually", 55)]),
        (
            {"Temperature": 40},
            "set_temperature",
            {"temperature": 40},
            [("turnOnManually", 40)],
        ),
        (
            FIXED_WARM,
            "set_temperature",
            {"temperature": 55},
            [("turnOnManually", 55), ("setFixedTemperature", 55)],
        ),
        (
            {"Temperature": -1},
            "set_temperature",
            {"temperature": 30},
            [("turnOnManually", 30)],
        ),
    ],
)
async def test_climate_commands(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    boiler: dict,
    service: str,
    data: dict,
    commands: list,
) -> None:
    """Each action sends the right commands."""
    api.state.update(boiler)
    await start(hass, entry)
    await call(hass, service, CLIMATE, **data)
    assert api.commands == commands
    expected = "heat" if api.state["Power"] == "ON" else "off"
    assert state(hass, CLIMATE) == expected


async def test_climate_state(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """The climate entity shows the boiler's data."""
    api.state.update(HEATING, Temperature="41.5")
    await start(hass, entry)
    attributes = hass.states.get(CLIMATE).attributes
    assert attributes["current_temperature"] == 41.5
    assert attributes["temperature"] == 41
    assert attributes["estimated_target_time"] == HEATING["estimatedTargetTime"]


@pytest.mark.parametrize(
    ("now", "clock", "expected"),
    [
        # As recorded: at 02:39 the boiler said 04:39.
        ("2026-12-19 02:39:20", "04:39", "2026-12-19T02:39:00+00:00"),
        ("2026-12-19 23:30:00", "01:15", "2026-12-19T23:15:00+00:00"),
        # Heating takes a bit longer than estimated.
        ("2026-12-19 04:41:00", "04:38", "2026-12-19T02:38:00+00:00"),
        ("2026-12-20 00:03:00", "23:58", "2026-12-19T21:58:00+00:00"),
        ("2026-12-19 02:38:25", "soon", "unknown"),
        ("2026-12-19 02:38:25", None, "unknown"),
    ],
)
async def test_estimated_time(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    now: str,
    clock: str | None,
    expected: str,
) -> None:
    """The time without a date becomes a moment, also around midnight."""
    await hass.config.async_set_time_zone("Asia/Jerusalem")
    # Israel is two hours ahead of UTC in winter.
    freezer.move_to(datetime.fromisoformat(f"{now}+02:00"))
    api.state.update(HEATING, estimatedTargetTime=clock)
    await start(hass, entry)
    assert state(hass, ESTIMATED) == expected
    assert hass.states.get(ESTIMATED).attributes["device_class"] == "timestamp"


async def test_estimated_time_unknown_when_idle(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """There is no estimate while the boiler is off."""
    api.state["estimatedTargetTime"] = "04:38"
    await start(hass, entry)
    assert state(hass, ESTIMATED) == "unknown"


async def test_current(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """The current sensor can be used for statistics."""
    api.state["Energy"] = "11.5"
    await start(hass, entry)
    current = hass.states.get(CURRENT)
    assert current.state == "11.5"
    assert current.attributes["device_class"] == "current"
    assert current.attributes["state_class"] == "measurement"
    assert current.attributes["unit_of_measurement"] == "A"


async def test_shower_switch(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """One shower switch heats the water, and the others stay off."""
    await call(hass, "turn_on", SHOWER_2)
    assert api.commands == [("turnOnManually", 50)]
    assert state(hass, SHOWER_2) == "on"
    assert state(hass, SHOWER_3) == "off"

    await loaded.runtime_data.async_refresh()
    await call(hass, "turn_off", SHOWER_2)
    assert api.commands[-1] == ("turnOffManually", None)
    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_2) == "off"
    assert state(hass, SHOWER_3) == "off"


@pytest.mark.parametrize("boiler", [FIXED_ON, FIXED_WARM])
async def test_shower_switch_with_fixed_temperature(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry, boiler: dict
) -> None:
    """The switch stays visible, says why it can't be used and stops nothing."""
    api.state = dict(boiler)
    await start(hass, entry)
    assert state(hass, SHOWER_2) == "off"
    with pytest.raises(ServiceValidationError, match="Fixed temperature is on"):
        await call(hass, "turn_on", SHOWER_2)
    await call(hass, "turn_off", SHOWER_2)
    assert state(hass, SHOWER_2) == "off"
    assert api.commands == []


async def test_shower_switch_while_heating(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Heating that was started in another way gets the target of the switch."""
    api.state = dict(HEATING)
    await start(hass, entry)
    await call(hass, "turn_off", SHOWER_2)
    assert api.commands == []

    await call(hass, "turn_on", SHOWER_2)
    assert api.commands == [("turnOnManually", 50)]
    assert state(hass, SHOWER_2) == "on"
    assert hass.states.get(CLIMATE).attributes["temperature"] == 50


async def test_change_shower_switch(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """Another switch takes over at once, and only that one stops the heating."""
    await call(hass, "turn_on", SHOWER_2)
    await call(hass, "turn_on", SHOWER_3)
    assert api.commands == [("turnOnManually", 50), ("turnOnManually", 56)]
    assert state(hass, SHOWER_2) == "off"
    assert state(hass, SHOWER_3) == "on"
    assert hass.states.get(CLIMATE).attributes["temperature"] == 56

    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_3) == "on"
    await call(hass, "turn_off", SHOWER_2)
    assert len(api.commands) == 2
    await call(hass, "turn_off", SHOWER_3)
    assert api.commands[-1] == ("turnOffManually", None)
    assert state(hass, SHOWER_3) == "off"


async def test_failed_change_keeps_shower_switch(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The first switch stays on when the new target wasn't accepted."""
    await call(hass, "turn_on", SHOWER_2)
    api.failures = {"turnOnManually": TIMEOUT}
    with pytest.raises(HomeAssistantError, match="command to Dolphin failed"):
        await call(hass, "turn_on", SHOWER_3)
    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_2) == "on"
    assert state(hass, SHOWER_3) == "off"
    assert hass.states.get(CLIMATE).attributes["temperature"] == 50


async def test_commands_update_all_entities_at_once(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """Quick commands don't wait for the next update."""
    await call(hass, "turn_on", SHOWER_2)
    assert state(hass, CLIMATE) == "heat"
    await call(hass, "turn_off", SHOWER_2)
    assert state(hass, CLIMATE) == "off"

    await call(hass, "set_temperature", CLIMATE, temperature=56)
    assert state(hass, CLIMATE) == "heat"
    assert state(hass, SHOWER_3) == "on"

    await call(hass, "turn_on", FIXED)
    assert state(hass, SHOWER_3) == "off"
    await call(hass, "turn_off", FIXED)
    assert state(hass, CLIMATE) == "off"

    reads = api.count("getMainScreenData")
    await call(hass, "turn_on", SABBATH)
    assert api.count("getMainScreenData") == reads + 1


async def test_shower_switch_off_when_done(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The switch turns off when the boiler stops by itself."""
    await call(hass, "turn_on", SHOWER_2)
    api.state["Power"] = "OFF"
    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_2) == "off"


@pytest.mark.parametrize(
    ("boiler", "commands"),
    [
        ({"Temperature": 50}, [("turnOnManually", 50)]),
        ({"Temperature": -1}, [("turnOnManually", 50)]),
    ],
)
async def test_shower_switch_water_temperature(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    boiler: dict,
    commands: list,
) -> None:
    """The same temperature and a missing reading don't block heating."""
    api.state.update(boiler)
    await start(hass, entry)
    await call(hass, "turn_on", SHOWER_2)
    assert api.commands == commands


@pytest.mark.parametrize(
    ("boiler", "active"),
    [
        (HEATING | {"targetTemperature": 50}, SHOWER_2),
        (HEATING | {"targetTemperature": 56}, SHOWER_3),
        (HEATING | {"targetTemperature": 60}, None),
        (IDLE, None),
        (FIXED_ON | {"targetTemperature": 50}, None),
    ],
)
async def test_shower_switch_follows_target(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    boiler: dict,
    active: str | None,
) -> None:
    """The switch with the boiler's target is on, also after a restart."""
    api.state = dict(boiler)
    await start(hass, entry)
    for entity_id in (SHOWER_2, SHOWER_3):
        assert state(hass, entity_id) == ("on" if entity_id == active else "off")


async def test_shower_switch_after_climate_change(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """A target from the climate entity turns the shower switch off."""
    await call(hass, "turn_on", SHOWER_2)
    await call(hass, "set_temperature", CLIMATE, temperature=60)
    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_2) == "off"
    assert state(hass, CLIMATE) == "heat"


async def test_shower_switch_stays_when_temperatures_change(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """Dolphin may update the shower temperatures during heating."""
    await call(hass, "turn_on", SHOWER_2)
    api.state["showerTemperature"] = [{"drop": 1, "temp": 42}, {"drop": 2, "temp": 51}]
    await loaded.runtime_data.async_refresh()
    assert state(hass, SHOWER_2) == "on"


async def test_lost_answer(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The switches show the real target when only the answer was lost."""
    await call(hass, "turn_on", SHOWER_2)
    api.lost_answers = {"turnOnManually"}
    with pytest.raises(HomeAssistantError, match="command to Dolphin failed"):
        await call(hass, "turn_on", SHOWER_3)
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state(hass, SHOWER_2) == "off"
    assert state(hass, SHOWER_3) == "on"
    assert hass.states.get(CLIMATE).attributes["temperature"] == 56


async def test_missing_shower_data(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Shower switches are unavailable without shower temperatures."""
    del api.state["showerTemperature"]
    await start(hass, entry)
    assert state(hass, SHOWER_2) == "unavailable"
    assert state(hass, SABBATH) == "off"


async def test_sabbath(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The other entities stay visible in Sabbath mode."""
    await call(hass, "turn_on", SABBATH)
    await loaded.runtime_data.async_refresh()
    assert state(hass, SABBATH) == "on"
    assert state(hass, CLIMATE) == "off"
    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 15
    assert state(hass, SHOWER_2) == "off"

    await call(hass, "turn_off", SABBATH)
    await loaded.runtime_data.async_refresh()
    assert state(hass, CLIMATE) == "off"
    assert [name for name, _ in api.commands] == ["enableShabbat", "disableShabbat"]


@pytest.mark.parametrize(
    ("service", "entity_id", "data"),
    [
        ("turn_on", CLIMATE, {}),
        ("turn_off", CLIMATE, {}),
        ("set_hvac_mode", CLIMATE, {"hvac_mode": "heat"}),
        ("set_temperature", CLIMATE, {"temperature": 55}),
        ("turn_on", WATER_HEATER, {}),
        ("turn_off", WATER_HEATER, {}),
        ("set_operation_mode", WATER_HEATER, {"operation_mode": "electric"}),
        ("set_temperature", WATER_HEATER, {"temperature": 55}),
        ("turn_on", SHOWER_2, {}),
        ("turn_off", SHOWER_2, {}),
        ("turn_on", FIXED, {}),
        ("turn_off", FIXED, {}),
    ],
)
async def test_sabbath_blocks_commands(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    service: str,
    entity_id: str,
    data: dict,
) -> None:
    """Nothing is sent, and the user is told why."""
    api.state = dict(SABBATH_ON)
    await start(hass, entry)
    with pytest.raises(ServiceValidationError, match="Turn off Sabbath mode"):
        await call(hass, service, entity_id, **data)
    assert api.commands == []


@pytest.mark.parametrize(
    ("boiler", "switch", "commands"),
    [
        (HEATING | {"targetTemperature": 50}, SHOWER_2, ["turnOffManually"]),
        (FIXED_ON, FIXED, ["turnOffManually", "turnOffFixedTemperature"]),
        (FIXED_WARM, FIXED, ["turnOffFixedTemperature"]),
        (HEATING | {"targetTemperature": 60}, None, ["turnOffManually"]),
    ],
)
async def test_sabbath_turns_other_switches_off(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    boiler: dict,
    switch: str | None,
    commands: list[str],
) -> None:
    """The other switches go off first, and are still off afterwards."""
    api.state = dict(boiler)
    await start(hass, entry)
    if switch:
        assert state(hass, switch) == "on"

    await call(hass, "turn_on", SABBATH)
    assert [name for name, _ in api.commands] == [*commands, "enableShabbat"]
    assert state(hass, SABBATH) == "on"
    for entity_id in (SHOWER_2, SHOWER_3, FIXED, CLIMATE):
        assert state(hass, entity_id) == "off"

    await call(hass, "turn_off", SABBATH)
    for entity_id in (SABBATH, SHOWER_2, SHOWER_3, FIXED, CLIMATE):
        assert state(hass, entity_id) == "off"


async def test_sabbath_not_turned_on_when_heating_continues(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """Sabbath mode stays off when the heating can't be stopped."""
    await call(hass, "turn_on", SHOWER_2)
    api.failures = {"turnOffManually": TIMEOUT}
    with pytest.raises(HomeAssistantError, match="command to Dolphin failed"):
        await call(hass, "turn_on", SABBATH)
    assert state(hass, SABBATH) == "off"
    assert state(hass, SHOWER_2) == "on"
    assert api.count("enableShabbat") == 0


async def test_heating_in_sabbath_mode(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Heating by Dolphin itself doesn't turn a shower switch on."""
    api.state = HEATING | {"Shabbat": "ON", "targetTemperature": 50}
    await start(hass, entry)
    assert state(hass, SHOWER_2) == "off"
    assert state(hass, CLIMATE) == "heat"


async def test_sabbath_turned_off_in_the_app(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """The API stops sending the field when Sabbath mode is off."""
    api.state = dict(SABBATH_ON)
    await start(hass, entry)
    assert state(hass, SABBATH) == "on"

    api.state = dict(IDLE)
    assert "Shabbat" not in api.state
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state(hass, SABBATH) == "off"
    assert state(hass, CLIMATE) == "off"


async def test_fixed_temperature(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Fixed temperature uses the current target."""
    api.state.update(HEATING)
    await start(hass, entry)
    await call(hass, "turn_on", FIXED)
    assert state(hass, FIXED) == "on"
    await call(hass, "turn_off", FIXED)
    assert state(hass, FIXED) == "off"
    assert api.commands == [
        ("setFixedTemperature", 41),
        ("turnOffFixedTemperature", None),
    ]


async def test_fixed_temperature_without_target(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """An idle boiler has no target, so there is no temperature to send."""
    assert api.state["targetTemperature"] is None
    with pytest.raises(ServiceValidationError, match="no target temperature yet"):
        await call(hass, "turn_on", FIXED)
    assert api.commands == []
    assert state(hass, FIXED) == "off"


async def test_fixed_temperature_uses_last_target(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The last target is remembered after the heating stopped."""
    await call(hass, "turn_on", SHOWER_2)
    await call(hass, "turn_off", SHOWER_2)
    await call(hass, "turn_on", FIXED)
    assert api.commands[-1] == ("setFixedTemperature", 50)


@pytest.mark.parametrize(
    ("service", "entity_id", "data"),
    [
        ("set_temperature", CLIMATE, {"temperature": 50}),
        ("set_temperature", WATER_HEATER, {"temperature": 50}),
        ("turn_on", SHOWER_2, {}),
    ],
)
async def test_water_is_warm_enough(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    service: str,
    entity_id: str,
    data: dict,
) -> None:
    """The user is told that the water is already warmer than the target."""
    api.state["Temperature"] = 55
    await start(hass, entry)
    with pytest.raises(ServiceValidationError, match=r"already at 55 °C.*to 50 °C"):
        await call(hass, service, entity_id, **data)
    assert api.commands == []


async def test_water_heater(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The water heater and the climate entity control the same boiler."""
    assert state(hass, WATER_HEATER) == "off"
    attributes = hass.states.get(WATER_HEATER).attributes
    assert attributes["friendly_name"] == "Home boiler"
    assert attributes["current_temperature"] == 15
    assert attributes["temperature"] is None

    await call(hass, "set_temperature", WATER_HEATER, temperature=56)
    assert state(hass, WATER_HEATER) == "electric"
    assert hass.states.get(WATER_HEATER).attributes["temperature"] == 56
    assert state(hass, CLIMATE) == "heat"
    assert state(hass, SHOWER_3) == "on"

    await call(hass, "turn_off", WATER_HEATER)
    assert state(hass, CLIMATE) == "off"
    await call(hass, "turn_on", WATER_HEATER)
    assert api.commands == [
        ("turnOnManually", 56),
        ("turnOffManually", None),
        ("turnOnManually", 71),
    ]


async def test_water_heater_modes(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """The modes turn the boiler on and off in the user interface."""
    attributes = hass.states.get(WATER_HEATER).attributes
    assert set(attributes["operation_list"]) == {"electric", "off"}
    for mode, commands in (
        ("off", []),
        ("electric", [("turnOnManually", 71)]),
        ("electric", [("turnOnManually", 71)]),
        ("off", [("turnOnManually", 71), ("turnOffManually", None)]),
    ):
        await call(hass, "set_operation_mode", WATER_HEATER, operation_mode=mode)
        assert state(hass, WATER_HEATER) == mode
        assert api.commands == commands


@pytest.mark.parametrize("entity_id", [CLIMATE, WATER_HEATER])
async def test_lowest_target(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry, entity_id: str
) -> None:
    """Dolphin heats to the maximum when the target is too low."""
    assert hass.states.get(entity_id).attributes["min_temp"] == 30
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_temperature", entity_id, temperature=29)
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_temperature", entity_id, temperature=72)
    assert api.commands == []
    await call(hass, "set_temperature", entity_id, temperature=30)
    assert api.commands == [("turnOnManually", 30)]


async def test_idle_attributes(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """There is no target while idle, and showers have their temperature."""
    assert hass.states.get(CLIMATE).attributes["temperature"] is None
    assert hass.states.get(SHOWER_2).attributes["shower_temperature"] == 50
    assert state(hass, CURRENT) == "0"


@pytest.mark.parametrize(
    ("service", "entity_id", "boiler"),
    [
        ("turn_on", CLIMATE, {}),
        ("turn_off", CLIMATE, FIXED_ON),
        ("turn_on", SHOWER_2, {}),
        ("turn_on", SABBATH, {}),
        ("turn_off", SABBATH, SABBATH_ON),
        ("turn_on", FIXED, HEATING),
        ("turn_off", FIXED, FIXED_WARM),
    ],
)
async def test_failed_command(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    service: str,
    entity_id: str,
    boiler: dict,
) -> None:
    """A failed command is shown to the user and doesn't change the state."""
    api.state.update(boiler)
    await start(hass, entry)
    before = state(hass, entity_id)
    for endpoint in (
        "turnOnManually",
        "turnOffManually",
        "enableShabbat",
        "disableShabbat",
        "setFixedTemperature",
        "turnOffFixedTemperature",
    ):
        api.failures[endpoint] = TIMEOUT
    with pytest.raises(HomeAssistantError, match=r"failed.*no answer"):
        await call(hass, service, entity_id)
    assert state(hass, entity_id) == before
