"""Tests for the API client's data handling."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.dolphin.API.dolphin import Dolphin
from custom_components.dolphin.API.exceptions import (
    DolphinAuthError,
    DolphinResponseError,
)
from custom_components.dolphin.API.models import Device, User, to_number

from .conftest import DEVICE, EMAIL, FakeDolphin


@pytest.mark.parametrize(
    ("value", "number"),
    [
        (45, 45),
        (45.5, 45.5),
        ("45", 45),
        ("45.5", 45.5),
        (0, 0),
        ("", None),
        ("warm", None),
        (None, None),
        (True, None),
        (float("nan"), None),
        ("inf", None),
    ],
)
def test_to_number(value: Any, number: float | None) -> None:
    """Numbers may arrive as text."""
    assert to_number(value) == number


def test_update_keeps_missing_fields() -> None:
    """A field that is missing from a response keeps its last value."""
    device = Device(
        {
            "Power": "ON",
            "Temperature": 45,
            "targetTemperature": 60,
            "estimatedTargetTime": "18:30",
        }
    )
    device.update_from_dict({})
    assert (device.power, device.temperature, device.targetTemperature) == (
        True,
        45,
        60,
    )
    assert device.estimatedTargetTime is None


@pytest.mark.parametrize("reading", [0, -1, "0"])
def test_no_temperature_reading(reading: Any) -> None:
    """Zero and below replace the last temperature with no reading."""
    device = Device({"Temperature": 45})
    assert device.update_from_dict({"Temperature": reading}).temperature is None


async def test_not_logged_in(hass: HomeAssistant, api: FakeDolphin) -> None:
    """Nothing is sent without an API key."""
    client = Dolphin(async_get_clientsession(hass))
    with pytest.raises(DolphinAuthError):
        await client.getDevices(User(EMAIL))
    assert api.requests == []


async def test_unexpected_energy_meter_data(
    hass: HomeAssistant, api: FakeDolphin
) -> None:
    """An answer of the wrong type is an error."""
    api.failures = {"isEnergyMeter": "[]"}
    client = Dolphin(async_get_clientsession(hass))
    with pytest.raises(DolphinResponseError):
        await client.isEnergyMeter(User(EMAIL, "key"), DEVICE)
