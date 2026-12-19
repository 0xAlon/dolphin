"""Tests for the config flow."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    CONNECTION_ERROR,
    DEVICE,
    EMAIL,
    HTTP_500,
    PASSWORD,
    TIMEOUT,
    FakeDolphin,
)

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
        (TIMEOUT, "cannot_connect"),
        (CONNECTION_ERROR, "cannot_connect"),
        (HTTP_500, "cannot_connect"),
        ("", "cannot_connect"),
    ],
)
async def test_login_errors(
    hass: HomeAssistant,
    api: FakeDolphin,
    failure: Exception | str,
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
    await loaded.runtime_data.async_refresh()
    assert [(d["deviceName"], d["email"]) for _, d in api.requests] == [(DEVICE, EMAIL)]


async def test_same_account(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry
) -> None:
    """An account can only be added once, however it is typed."""
    result = await hass.config_entries.flow.async_init(
        "dolphin",
        context={"source": SOURCE_USER},
        data={"Username": f" {EMAIL.upper()} ", "Password": PASSWORD},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("source", ["reauth", "reconfigure"])
async def test_new_password(
    hass: HomeAssistant, api: FakeDolphin, loaded: MockConfigEntry, source: str
) -> None:
    """A new password is checked, saved and used."""
    api.accounts[EMAIL] = "new-password"
    if source == "reauth":
        result = await loaded.start_reauth_flow(hass)
    else:
        result = await loaded.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["username"] == EMAIL

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"Password": "wrong"}
    )
    assert result["errors"] == {"base": "auth"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"Password": "new-password"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == f"{source}_successful"
    assert loaded.data == {"Username": EMAIL, "Password": "new-password"}
    assert hass.states.get("climate.home_boiler").state == "off"
