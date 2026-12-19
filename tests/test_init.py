"""Tests for setup, polling and recovery."""

import asyncio
import json
from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from .conftest import (
    AUTH_FAILURE,
    CONNECTION_ERROR,
    DEVICE,
    EMAIL,
    HTTP_500,
    PASSWORD,
    TIMEOUT,
    FakeDolphin,
)

CLIMATE = "climate.home_boiler"
CURRENT = "sensor.ab12_cd_electric_current"


async def poll(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int = 31
) -> None:
    """Move time forward to the next poll."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("failures", "state"),
    [
        ({"getAPIkey": "failed"}, ConfigEntryState.SETUP_ERROR),
        ({"getAPIkey": ""}, ConfigEntryState.SETUP_RETRY),
        ({"getAPIkey": TIMEOUT}, ConfigEntryState.SETUP_RETRY),
        ({"getAPIkey": CONNECTION_ERROR}, ConfigEntryState.SETUP_RETRY),
        ({"getDevices": HTTP_500}, ConfigEntryState.SETUP_RETRY),
        ({"getDevices": "<html>"}, ConfigEntryState.SETUP_RETRY),
        ({"getDevices": '{"a": 1}'}, ConfigEntryState.SETUP_RETRY),
        ({"isEnergyMeter": TIMEOUT}, ConfigEntryState.SETUP_RETRY),
        ({"getMainScreenData": HTTP_500}, ConfigEntryState.SETUP_RETRY),
        ({"getMainScreenData": "[]"}, ConfigEntryState.SETUP_RETRY),
    ],
)
async def test_setup_failure(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    failures: dict,
    state: ConfigEntryState,
) -> None:
    """Only a rejected login stops the setup; everything else is tried again."""
    api.failures = failures
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is state


async def test_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entry can be unloaded."""
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    "failure", [TIMEOUT, CONNECTION_ERROR, HTTP_500, "<html>", '{"Error": "Busy"}']
)
async def test_failed_poll_recovers(
    hass: HomeAssistant,
    api: FakeDolphin,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    failure: Exception | str,
) -> None:
    """A failed poll makes entities unavailable until the next good poll."""
    api.failures = {"getMainScreenData": failure}
    await poll(hass, freezer)
    await poll(hass, freezer)
    states = [s for s in hass.states.async_all() if s.domain != "person"]
    assert len(states) == 12
    assert {state.state for state in states} == {"unavailable"}
    assert caplog.text.count("Error fetching dolphin data") == 1
    assert not [r for r in caplog.records if r.exc_info and r.levelname != "DEBUG"]

    api.failures = {}
    await poll(hass, freezer)
    assert hass.states.get(CLIMATE).state == "off"


async def test_new_key_when_rejected(
    hass: HomeAssistant,
    api: FakeDolphin,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A rejected API key is replaced without the user noticing."""
    api.keys.clear()
    api.state["Temperature"] = 47
    await poll(hass, freezer)
    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 47
    assert api.count("getAPIkey") == 2


async def test_one_login_for_simultaneous_calls(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """A poll and a command share one new login."""
    coordinator = loaded.runtime_data
    api.keys.clear()
    await asyncio.gather(
        coordinator.async_refresh(),
        coordinator.async_set_sabbath_mode(DEVICE, True),
    )
    assert coordinator.last_update_success
    assert len(api.commands) == 1
    assert api.count("getAPIkey") == 2


async def test_new_key_rejected(
    hass: HomeAssistant,
    api: FakeDolphin,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """If the new key is rejected too, the next poll tries again."""
    api.failures = {"getMainScreenData": json.dumps(AUTH_FAILURE)}
    await poll(hass, freezer)
    assert hass.states.get(CLIMATE).state == "unavailable"
    api.failures = {}
    await poll(hass, freezer)
    assert hass.states.get(CLIMATE).state == "off"


async def test_changed_password(
    hass: HomeAssistant,
    api: FakeDolphin,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A rejected password is sent once, and the user is asked for the new one."""
    api.keys.clear()
    api.accounts[EMAIL] = "changed"
    for _ in range(5):
        await poll(hass, freezer)
    assert hass.states.get(CLIMATE).state == "unavailable"
    assert api.count("getAPIkey") == 2
    (flow,) = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"


async def test_migration(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """An entry from version 1 gets the account as unique ID."""
    assert (entry.unique_id, entry.minor_version) == (None, 1)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert (entry.unique_id, entry.version, entry.minor_version) == (EMAIL, 1, 2)
    assert entry.data == {"Username": EMAIL, "Password": PASSWORD}


async def test_migration_of_duplicate(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> None:
    """Only one entry can have the account as unique ID."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    second = MockConfigEntry(domain="dolphin", data=dict(entry.data))
    second.add_to_hass(hass)
    await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert (second.unique_id, second.minor_version) == (None, 2)


async def test_entry_from_newer_version(hass: HomeAssistant, api: FakeDolphin) -> None:
    """An entry that a later version changed isn't loaded."""
    newer = MockConfigEntry(domain="dolphin", version=2, data={})
    newer.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(newer.entry_id)
    assert newer.state is ConfigEntryState.MIGRATION_ERROR


async def test_removed_boiler(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Removing one boiler from the account doesn't affect the other.

    The API answers with the same error as for a rejected key.
    """
    api.devices[EMAIL].insert(0, {"deviceName": "EF34", "nickname": "Old"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("water_heater.old").state == "off"

    del api.devices[EMAIL][0]
    api.state["Temperature"] = 47
    for _ in range(3):
        await poll(hass, freezer)
    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 47
    assert hass.states.get("water_heater.old").state == "unavailable"
    assert api.count("getAPIkey") == 2


@pytest.mark.parametrize("at_startup", [True, False])
async def test_offline_boiler(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    at_startup: bool,
) -> None:
    """An offline boiler doesn't affect the other one, also at startup."""
    caplog.set_level("INFO")
    api.devices[EMAIL].append({"deviceName": "EF34", "nickname": "Second"})
    if at_startup:
        api.offline = {"EF34"}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    api.offline = {"EF34"}
    for _ in range(2):
        await poll(hass, freezer)
    assert hass.states.get(CLIMATE).state == "off"
    for entity_id in (
        "water_heater.second",
        "switch.ef34_sabbath_mode",
        "switch.ef34_drop1",
        "sensor.ef34_estimated_target_time",
    ):
        assert hass.states.get(entity_id).state == "unavailable"
    assert caplog.text.count("Boiler EF34 is offline") == 1

    api.offline = set()
    await poll(hass, freezer)
    assert hass.states.get("water_heater.second").state == "off"
    assert hass.states.get("switch.ef34_sabbath_mode").state == "off"
    assert caplog.text.count("Boiler EF34 is online again") == 1


async def test_two_accounts(
    hass: HomeAssistant,
    api: FakeDolphin,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Each account keeps using its own login."""
    other = "other@example.com"
    api.accounts[other] = "other-password"
    api.devices[other] = [{"deviceName": "EF34", "nickname": None}]
    second = MockConfigEntry(
        domain="dolphin", data={"Username": other, "Password": "other-password"}
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("water_heater.dolphin").state == "off"

    api.requests.clear()
    await poll(hass, freezer)
    assert {
        (data["deviceName"], data["email"], api.keys[data["API_Key"]])
        for _, data in api.requests
    } == {(DEVICE, EMAIL, EMAIL), ("EF34", other, other)}


@pytest.mark.parametrize(
    ("answer", "exists"), [("1", True), (1, True), ("0", False), (None, False)]
)
async def test_energy_meter(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    answer: object,
    exists: bool,
) -> None:
    """The current sensor is only created for boilers that measure it."""
    api.energy_meter = answer
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (hass.states.get(CURRENT) is not None) is exists


@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("answer", [HTTP_500, '{"isEnergyMeter": "0"}', "[]"])
async def test_energy_meter_wrong_answer(
    hass: HomeAssistant,
    api: FakeDolphin,
    entry: MockConfigEntry,
    known: bool,
    answer: Exception | str,
) -> None:
    """A wrong answer doesn't block the setup or remove an existing sensor.

    In the recording, the same boiler answers "1" and, a moment later, "0".
    """
    registry = er.async_get(hass)
    sensor = ("sensor", "dolphin", "dolphin.ab12_cd_electric_current")
    if known:
        registry.async_get_or_create(
            *sensor,
            suggested_object_id="ab12_cd_electric_current",
            config_entry=entry,
        )
    api.failures = {"isEnergyMeter": answer}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).state == "off"
    assert (hass.states.get(CURRENT) is not None) is known


async def test_climate_is_deprecated(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Users of the climate entity get a notice until they disable it."""
    issues = ir.async_get(hass).issues
    key = ("dolphin", f"climate_deprecated_{loaded.entry_id}")
    assert issues[key].translation_placeholders == {"entities": CLIMATE}
    assert hass.states.get(CLIMATE).state == "off"

    er.async_get(hass).async_update_entity(
        CLIMATE, disabled_by=er.RegistryEntryDisabler.USER
    )
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    assert key not in issues
    assert hass.states.get(CLIMATE) is None
    assert hass.states.get("water_heater.home_boiler").state == "off"


async def test_notice_is_removed_with_the_account(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Nothing is left after removing the account."""
    assert await hass.config_entries.async_remove(loaded.entry_id)
    assert not [key for key in ir.async_get(hass).issues if key[0] == "dolphin"]


async def test_new_installation_has_no_climate(
    hass: HomeAssistant, api: FakeDolphin
) -> None:
    """New users only get the water heater, and no notice."""
    new = MockConfigEntry(
        domain="dolphin", data={"Username": EMAIL, "Password": PASSWORD}
    )
    new.add_to_hass(hass)
    assert await hass.config_entries.async_setup(new.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("water_heater.home_boiler").state == "off"
    assert hass.states.async_all("climate") == []
    assert not [key for key in ir.async_get(hass).issues if key[0] == "dolphin"]
