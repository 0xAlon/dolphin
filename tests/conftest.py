"""Shared fixtures: a fake Dolphin API and a config entry that uses it."""

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from aiohttp import ClientConnectionError
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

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
        # Endpoint name -> HTTP status, exception or raw body to answer with.
        self.failures: dict[str, int | Exception | str] = {}
        # Commands that work, but whose answer never arrives.
        self.lost_answers: set[str] = set()
        self.commands: list[tuple[str, Any]] = []
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def count(self, endpoint: str) -> int:
        """Return how often an endpoint was requested."""
        return sum(1 for name, _ in self.requests if name == endpoint)

    async def handle(
        self, method: str, url: Any, data: dict[str, Any]
    ) -> AiohttpClientMockResponse:
        """Answer a request."""
        endpoint = url.path.rsplit("/", 1)[-1].removesuffix(".php")
        self.requests.append((endpoint, data))

        failure = self.failures.get(endpoint)
        if isinstance(failure, Exception):
            raise failure
        if isinstance(failure, int):
            return AiohttpClientMockResponse(method, url, status=failure)
        body = failure if failure is not None else self._answer(endpoint, data)
        if endpoint in self.lost_answers:
            raise TimeoutError
        return AiohttpClientMockResponse(
            method, url, text=body if isinstance(body, str) else json.dumps(body)
        )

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


CONNECTION_ERROR = ClientConnectionError("no route")


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""


@pytest.fixture
def api(aioclient_mock: AiohttpClientMocker) -> FakeDolphin:
    """Return the fake API."""
    fake = FakeDolphin()
    aioclient_mock.post(
        re.compile(r"^https://api\.dolphinboiler\.com/HA/V1/"), side_effect=fake.handle
    )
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
    return config_entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, api: FakeDolphin, entry: MockConfigEntry
) -> MockConfigEntry:
    """Return a config entry that is set up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
