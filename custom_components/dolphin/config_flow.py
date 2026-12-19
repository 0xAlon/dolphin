"""Config flow for the Dolphin integration."""

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from dolphin_boiler_api import DolphinClient, DolphinError, DolphinLoginError
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_PASSWORD, CONF_USERNAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class DolphinConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the Dolphin login."""

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add an account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            user_input = {**user_input, CONF_USERNAME: username}
            await self.async_set_unique_id(username.lower())
            self._abort_if_unique_id_configured()
            errors = await self._async_check(username, user_input[CONF_PASSWORD])
            if not errors:
                return self.async_create_entry(title=username, data=user_input)

        # Keep the user name after an error, but never send the password back.
        username = (user_input or {}).get(CONF_USERNAME, vol.UNDEFINED)
        return self.async_show_form(
            step_id="user",
            # Home Assistant replaces voluptuous with a compatible library at runtime.
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {
                    vol.Required(CONF_USERNAME, default=username): TextSelector(),
                    vol.Required(CONF_PASSWORD): PASSWORD,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start when Dolphin rejects the saved password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        return await self._async_new_password(
            "reauth_confirm", self._get_reauth_entry(), user_input
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user change the password."""
        return await self._async_new_password(
            "reconfigure", self._get_reconfigure_entry(), user_input
        )

    async def _async_new_password(
        self, step_id: str, entry: ConfigEntry, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Check and save a new password for an existing account."""
        errors: dict[str, str] = {}
        username = entry.data[CONF_USERNAME]
        if user_input is not None:
            errors = await self._async_check(username, user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data={**entry.data, **user_input}
                )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {vol.Required(CONF_PASSWORD): PASSWORD}
            ),
            description_placeholders={"username": username},
            errors=errors,
        )

    async def _async_check(self, username: str, password: str) -> dict[str, str]:
        """Return the errors for the form when the login doesn't work."""
        client = DolphinClient(async_get_clientsession(self.hass), username)
        try:
            await client.login(password)
        except DolphinLoginError:
            return {"base": "auth"}
        except DolphinError as err:
            _LOGGER.warning("Could not check the Dolphin login: %s", err)
            return {"base": "cannot_connect"}
        return {}
