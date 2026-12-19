"""Shared fixtures: a fake Dolphin API and a config entry that uses it."""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from dolphin_boiler_api import (
    DolphinClient,
    DolphinConnectionError,
    DolphinResponseError,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

# Imported here so that Home Assistant finds this package, not its own test package.
import custom_components.dolphin  # noqa: F401

EMAIL = "user@example.com"
PASSWORD = "test-password"
DEVICE = "AB12 CD"


# Recorded from the real API, with personal data removed.
RECORDING = json.loads(
    (Path(__file__).parent / "fixtures" / "recording.json").read_text()
)
CHANGES = {change["step"]: change for change in RECORDING["changes"]}
AUTH_FAILURE = RECORDING["errors"]["getMainScreenData, wrong key"]["body"]


def main_screen(step: str) -> dict[str, Any]:
    """Return the recorded main screen after a step."""
    return deepcopy(CHANGES[step]["main_screen"][-1]["body"])


IDLE = RECORDING["devices"]["DEVICE_1"]["getMainScreenData"]["body"]
HEATING = main_screen("heat")
FIXED = main_screen("fixed temperature on")
SABBATH = main_screen("Sabbath mode on")
# Not recorded: fixed temperature is on, but the water is warm enough.
FIXED_WARM = IDLE | {"fixedTemperature": "ON", "Temperature": 45}

# Command -> recorded step, which has the answer and the main screen afterwards.
COMMANDS = {
    "turnOnManually": "heat",
    "turnOffManually": "stop heating",
    "setFixedTemperature": "fixed temperature on",
    "turnOffFixedTemperature": "fixed temperature off",
    "enableShabbat": "Sabbath mode on",
    "disableShabbat": "Sabbath mode off",
}


TIMEOUT = DolphinConnectionError("no answer in time")
CONNECTION_ERROR = DolphinConnectionError("no route")
HTTP_500 = DolphinResponseError("HTTP 500")


class FakeDolphin:
    """Answers with recorded Dolphin data and remembers the commands it gets.

    Only the device name, nickname and API keys are placeholders, because the
    real ones were removed from the recording.
    """

    def __init__(self) -> None:
        self.accounts = {EMAIL: PASSWORD}
        # API key -> account. Every login adds one, and the older ones keep working.
        self.keys: dict[str, str] = {}
        self.devices: dict[str, list[dict[str, Any]]] = {
            EMAIL: [
                RECORDING["getDevices"]["body"][0]
                | {"deviceName": DEVICE, "nickname": "Home boiler"}
            ]
        }
        recorded = RECORDING["devices"]["DEVICE_1"]
        self.energy_meter: Any = recorded["isEnergyMeter"]["body"]["isEnergyMeter"]
        self.state: dict[str, Any] = deepcopy(IDLE)
        # Devices that the API can't reach.
        self.offline: set[str] = set()
        # Endpoint name -> exception or raw body to answer with.
        self.failures: dict[str, Exception | str] = {}
        # Commands that work, but whose answer never arrives.
        self.lost_answers: set[str] = set()
        self.commands: list[tuple[str, Any]] = []
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def count(self, endpoint: str) -> int:
        """Return how often an endpoint was requested."""
        return sum(1 for name, _ in self.requests if name == endpoint)

    async def request(self, endpoint: str, data: dict[str, Any]) -> str:
        """Answer a request."""
        self.requests.append((endpoint, data))
        failure = self.failures.get(endpoint)
        if isinstance(failure, Exception):
            raise failure
        body = failure if failure is not None else self._answer(endpoint, data)
        if endpoint in self.lost_answers:
            raise TIMEOUT
        return body if isinstance(body, str) else json.dumps(body)

    def _answer(self, endpoint: str, data: dict[str, Any]) -> Any:
        email = data["email"]
        if endpoint == "getAPIkey":
            if self.accounts.get(email) != data["password"]:
                return RECORDING["errors"]["getAPIkey, wrong password"]["body"]
            key = f"key-{self.count(endpoint)}"
            self.keys[key] = email
            return key
        if self.keys.get(data["API_Key"]) != email:
            return AUTH_FAILURE
        if endpoint == "getDevices":
            return self.devices[email]
        if data["deviceName"] not in [d["deviceName"] for d in self.devices[email]]:
            return AUTH_FAILURE
        if data["deviceName"] in self.offline:
            return {"Error": "wifi_timeout"}
        if endpoint == "getMainScreenData":
            return self.state
        if endpoint == "isEnergyMeter":
            return {"isEnergyMeter": self.energy_meter}

        self.commands.append((endpoint, data.get("temperature")))
        step = COMMANDS[endpoint]
        after = main_screen(step)
        if "temperature" in data:
            after["targetTemperature"] = data["temperature"]
        # The readings that a test has set stay as they are.
        for reading in ("Temperature", "showerTemperature"):
            after[reading] = self.state.get(reading)
        self.state = after
        return CHANGES[step]["response"]["body"]


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeDolphin:
    """Return the fake API. The library itself has tests for the HTTP part."""
    fake = FakeDolphin()

    async def request(
        client: DolphinClient, endpoint: str, fields: dict[str, Any]
    ) -> str:
        return await fake.request(endpoint, fields)

    monkeypatch.setattr(DolphinClient, "_request", request)
    return fake


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry as version 1.0.2 created it."""
    config_entry = MockConfigEntry(
        domain="dolphin",
        title="dolphin",
        data={"Username": EMAIL, "Password": PASSWORD},
    )
    config_entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "climate",
        "dolphin",
        f"climate.{DEVICE.lower()}",
        suggested_object_id="home_boiler",
        config_entry=config_entry,
    )
    return config_entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> MockConfigEntry:
    """Return a config entry that is set up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
