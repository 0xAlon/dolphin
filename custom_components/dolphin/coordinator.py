"""Coordinator for the Dolphin integration."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .API.dolphin import Dolphin
from .API.exceptions import DolphinAuthError, DolphinError, DolphinLoginError
from .API.models import Device, User
from .const import DOMAIN, LOGIN_RETRY_INTERVAL, MAX_SHOWERS, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__package__)


class UpdateCoordinator(DataUpdateCoordinator[dict[str, Device]]):
    """Class to manage fetching Dolphin data from single endpoint."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        dolphin: Dolphin,
        user: User,
        password: str,
    ) -> None:
        """Initialize global Dolphin data updater."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.dolphin = dolphin
        self.user = user
        self.energy_meters: set[str] = set()
        # Device -> number of showers of the switch that is on, and its target.
        self.active_shower: dict[str, tuple[int, float]] = {}
        self._password = password
        self._login_lock = asyncio.Lock()

    def device_name(self, device: str) -> str:
        """Return the name the user gave the boiler."""
        for item in self.user.device:
            if item["deviceName"] == device and item.get("nickname") is not None:
                return item["nickname"]
        return "Dolphin"

    def device_info(self, device: str) -> DeviceInfo:
        """Return the device info, with the same name for every entity."""
        return DeviceInfo(identifiers={(DOMAIN, device)}, name=self.device_name(device))

    def check_sabbath_mode(self, device: str) -> None:
        """Raise an error for the user when Sabbath mode blocks a command."""
        if self.data[device].shabbat:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="sabbath_mode"
            )

    async def async_login(self) -> None:
        """Get an API key."""
        await self.dolphin.getAPIKey(self.user, self._password)

    async def _async_call[T](
        self, method: Callable[..., Awaitable[T]], *args: Any
    ) -> T:
        """Call the API, getting a new API key once if the current one is rejected."""
        key = self.user.api
        try:
            return await method(self.user, *args)
        except DolphinAuthError:
            async with self._login_lock:
                # Another call may have logged in while this one was waiting.
                if self.user.api == key:
                    await self.async_login()
                    # A boiler that was removed from the account gives the same error.
                    await self.dolphin.getDevices(self.user)
            return await method(self.user, *args)

    async def _async_update_data(self) -> dict[str, Device]:
        """Fetch data from Dolphin."""
        try:
            data = await self._async_call(self.dolphin.update)
        except DolphinLoginError as err:
            # Don't send a rejected password every 30 seconds.
            self.update_interval = LOGIN_RETRY_INTERVAL
            raise UpdateFailed(f"Dolphin rejected the login: {err}") from err
        except DolphinError as err:
            raise UpdateFailed(f"Could not update from Dolphin: {err}") from err
        self.update_interval = UPDATE_INTERVAL
        self._match_showers(data)
        return data

    async def async_send(
        self, method: Callable[..., Awaitable[None]], *args: Any
    ) -> None:
        """Send a command, and tell the user when it fails."""
        try:
            await self._async_call(method, *args)
        except DolphinError as err:
            # The command may have worked if only the answer was lost.
            await self.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_stop_heating(self, device: str) -> None:
        """Turn off heating and fixed temperature, if they are on."""
        data = self.data[device]
        if data.power:
            await self.async_send(self.dolphin.turnOffManually, device)
            data.power = False
            self.active_shower.pop(device, None)
        # It would otherwise stay on and start heating again.
        if data.fixedTemperature:
            await self.async_send(self.dolphin.turnOffFixedTemperature, device)
            data.fixedTemperature = False
        self.async_update_listeners()

    def _match_showers(self, data: dict[str, Device]) -> None:
        """Find the shower switch that belongs to the target of each boiler."""
        for name, device in data.items():
            if not device.online:
                continue
            if not device.power or device.fixedTemperature or device.shabbat:
                self.active_shower.pop(name, None)
                continue
            target = device.targetTemperature
            # Keep the switch while its target is in use, also if Dolphin changes the
            # temperatures for the showers in the meantime.
            if name in self.active_shower and self.active_shower[name][1] == target:
                continue
            self.active_shower.pop(name, None)
            for showers in range(1, MAX_SHOWERS + 1):
                if target is not None and device.shower_temperature(showers) == target:
                    self.active_shower[name] = (showers, target)
                    break
