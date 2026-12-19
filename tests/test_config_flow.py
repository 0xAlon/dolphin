"""Tests for the config flow."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import CONNECTION_ERROR, DEVICE, EMAIL, PASSWORD, FakeDolphin

LOGIN = {"Username": EMAIL, "Password": PASSWORD}


def defaults(result: dict) -> dict:
    """Return the values filled in on the form."""
    return {
        str(key): key.default()
        for key in result["data_schema"].schema
        if callable(key.default)
    }


async def test_login(hass: HomeAssistant, api: FakeDolphin) -> None:
    """A working login creates the entry."""
    result = await hass.config_entries.flow.async_init(
        "dolphin", context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert defaults(result) == {}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == LOGIN


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        ("failed", "auth"),
        (TimeoutError(), "cannot_connect"),
        (CONNECTION_ERROR, "cannot_connect"),
        (500, "cannot_connect"),
        ("", "cannot_connect"),
    ],
)
async def test_login_errors(
    hass: HomeAssistant,
    api: FakeDolphin,
    failure: Exception | int | str,
    error: str,
) -> None:
    """A failed check shows an error, keeps the user name and can be retried."""
    api.failures = {"getAPIkey": failure}
    result = await hass.config_entries.flow.async_init(
        "dolphin", context={"source": SOURCE_USER}, data=LOGIN
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert defaults(result) == {"Username": EMAIL}

    api.failures = {}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_flow_does_not_change_running_account(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """Typing another user name doesn't affect an account that is set up."""
    await hass.config_entries.flow.async_init(
        "dolphin",
        context={"source": SOURCE_USER},
        data={"Username": "other@example.com", "Password": "wrong"},
    )
    api.requests.clear()
    await hass.data["dolphin"][loaded.entry_id].async_refresh()
    assert [(d["deviceName"], d["email"]) for _, d in api.requests] == [(DEVICE, EMAIL)]
