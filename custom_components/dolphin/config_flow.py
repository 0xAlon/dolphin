"""Config flow for dolphin integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .API.dolphin import Dolphin
from .API.exceptions import DolphinAuthError, DolphinError
from .API.models import User
from .const import CONF_PASSWORD, CONF_USERNAME, DOMAIN

_LOGGER = logging.getLogger(__name__)


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for dolphin."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Dolphin login."""
        errors: dict[str, str] = {}

        if user_input is not None:
            if not (error := await self._test_credentials(user_input)):
                return self.async_create_entry(title=DOMAIN, data=user_input)
            errors["base"] = error

        # Keep the user name after an error, but never send the password back.
        username = (user_input or {}).get(CONF_USERNAME, vol.UNDEFINED)
        return self.async_show_form(
            step_id="user",
            # Home Assistant replaces voluptuous with a compatible library at runtime.
            data_schema=vol.Schema(  # type: ignore[arg-type]
                {
                    vol.Required(CONF_USERNAME, default=username): str,
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors,
        )

    async def _test_credentials(self, user_input: dict[str, Any]) -> str | None:
        """Return an error key when the login doesn't work."""
        dolphin = Dolphin(async_get_clientsession(self.hass))
        try:
            await dolphin.getAPIKey(
                User(user_input[CONF_USERNAME]), user_input[CONF_PASSWORD]
            )
        except DolphinAuthError:
            return "auth"
        except DolphinError as err:
            _LOGGER.warning("Could not check the Dolphin login: %s", err)
            return "cannot_connect"
        return None
