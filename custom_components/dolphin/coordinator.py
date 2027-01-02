"""Coordinator for the Dolphin integration."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace

from dolphin_boiler_api import (
    DolphinAuthError,
    DolphinClient,
    DolphinDevice,
    DolphinError,
    DolphinLoginError,
    DolphinResponseError,
    DolphinStatus,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_PASSWORD,
    CONF_USERNAME,
    DOMAIN,
    MAX_SHOWERS,
    MAX_TEMPERATURE,
    MIN_TEMPERATURE,
    UPDATE_INTERVAL,
    unique_id,
)

_LOGGER = logging.getLogger(__name__)

type DolphinConfigEntry = ConfigEntry[DolphinCoordinator]

NO_STATUS = DolphinStatus(
    is_heating=False,
    temperature=None,
    target_temperature=None,
    estimated_end_time=None,
    shower_temperatures={},
    fixed_temperature=False,
    sabbath_mode=False,
    current=None,
    power=None,
    total_energy=None,
)


@dataclass(slots=True)
class Boiler:
    """What is known about one boiler."""

    device: DolphinDevice
    status: DolphinStatus = NO_STATUS
    online: bool = True
    has_energy_meter: bool = False
    last_target: float | None = None
    """The API only sends the target while it is in use."""
    active_shower: int | None = None
    """Number of showers of the switch that is on."""
    active_target: float | None = None
    """Target that belongs to the active shower switch."""

    def update(self, status: DolphinStatus) -> None:
        """Set a new status and find the shower switch that belongs to it."""
        self.status = status
        target = status.target_temperature
        if target is not None:
            self.last_target = target

        if not status.is_heating or status.fixed_temperature or status.sabbath_mode:
            self.active_shower = None
            return
        # Keep the switch while its target is in use, also if Dolphin changes the
        # temperatures for the showers in the meantime.
        if self.active_shower is not None and self.active_target == target:
            return
        self.active_target = target
        self.active_shower = next(
            (
                showers
                for showers in range(1, MAX_SHOWERS + 1)
                if target is not None
                and status.shower_temperatures.get(showers) == target
            ),
            None,
        )


class DolphinCoordinator(DataUpdateCoordinator[dict[str, Boiler]]):
    """Gets the status of every boiler and sends commands."""

    config_entry: DolphinConfigEntry

    def __init__(self, hass: HomeAssistant, entry: DolphinConfigEntry) -> None:
        """Create the coordinator for an account."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = DolphinClient(
            async_get_clientsession(hass), entry.data[CONF_USERNAME]
        )
        self._boilers: dict[str, Boiler] = {}
        self._device_ids: set[str] = set()
        self._login_lock = asyncio.Lock()

    async def _async_setup(self) -> None:
        """Log in and find the boilers of the account."""
        try:
            await self._async_login()
            for device_id, boiler in self._boilers.items():
                boiler.has_energy_meter = await self._async_has_energy_meter(device_id)
        except DolphinLoginError as err:
            raise _login_rejected() from err
        except DolphinError as err:
            raise _update_failed(err) from err

    async def _async_login(self) -> None:
        """Get an API key and the boilers of the account."""
        await self.client.login(self.config_entry.data[CONF_PASSWORD])
        devices = await self.client.get_devices()
        self._device_ids = {device.device_id for device in devices}
        for device in devices:
            self._boilers.setdefault(device.device_id, Boiler(device))

    async def _async_has_energy_meter(self, device_id: str) -> bool:
        """Return whether the boiler measures its electric current."""
        # The API has answered "no" for a boiler that has one. Don't let that remove a
        # sensor that already exists.
        if er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, unique_id(device_id, "electric_current")
        ):
            return True
        try:
            return await self.client.has_energy_meter(device_id)
        except DolphinResponseError as err:
            # Don't block the setup.
            _LOGGER.warning("Could not check for an energy meter: %s", err)
            return False

    async def _async_call[T](self, method: Callable[[], Awaitable[T]]) -> T:
        """Call the API, logging in again once if the API key is rejected."""
        key = self.client.api_key
        try:
            return await method()
        except DolphinAuthError:
            async with self._login_lock:
                # Another call may have logged in while this one was waiting.
                if self.client.api_key == key:
                    # A boiler that was removed from the account gives the same error.
                    await self._async_login()
            return await method()

    async def _async_update_data(self) -> dict[str, Boiler]:
        """Get the status of every boiler."""
        try:
            await self._async_call(self._async_update_boilers)
        except DolphinLoginError as err:
            raise _login_rejected() from err
        except DolphinError as err:
            raise _update_failed(err) from err
        return self._boilers

    async def _async_update_boilers(self) -> None:
        """Update the boilers. Only raise an error if it affects all of them."""
        errors: dict[str, DolphinResponseError] = {}
        for device_id, boiler in self._boilers.items():
            if device_id not in self._device_ids:
                # Removed from the account.
                boiler.online = False
                continue
            try:
                status = await self.client.get_status(device_id)
            except DolphinResponseError as err:
                errors[device_id] = err
                continue
            boiler.update(status)
            if not boiler.online:
                _LOGGER.info("Boiler %s is online again", device_id)
                boiler.online = True

        if errors and len(errors) == len(self._device_ids):
            raise next(iter(errors.values()))
        for device_id, error in errors.items():
            if self._boilers[device_id].online:
                _LOGGER.info("Boiler %s is offline: %s", device_id, error)
                self._boilers[device_id].online = False

    async def _async_send(
        self, command: Callable[..., Awaitable[None]], *args: str | float
    ) -> None:
        """Send a command, and tell the user when it fails."""
        try:
            await self._async_call(lambda: command(*args))
        except DolphinError as err:
            # The command may have worked if only the answer was lost.
            await self.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    def _check_sabbath_mode(self, device_id: str) -> None:
        """Raise an error for the user when Sabbath mode blocks a command."""
        if self.data[device_id].status.sabbath_mode:
            raise _not_possible("sabbath_mode")

    def _check_target(self, device_id: str, temperature: float) -> None:
        """Raise an error for the user when the water is already warm enough."""
        water = self.data[device_id].status.temperature
        if water is not None and temperature < water:
            raise _not_possible(
                "target_too_low", target=f"{temperature:g}", water=f"{water:g}"
            )

    async def _async_heat(self, device_id: str, temperature: float) -> None:
        """Start heating, or change the target."""
        await self._async_send(self.client.turn_on, device_id, temperature)
        boiler = self.data[device_id]
        boiler.update(
            replace(boiler.status, is_heating=True, target_temperature=temperature)
        )
        self.async_update_listeners()

    async def async_set_temperature(self, device_id: str, temperature: float) -> None:
        """Heat the water to a temperature."""
        self._check_sabbath_mode(device_id)
        # Home Assistant doesn't check the limits of water heaters.
        if not MIN_TEMPERATURE <= temperature <= MAX_TEMPERATURE:
            raise _not_possible(
                "target_out_of_range",
                target=f"{temperature:g}",
                min=str(MIN_TEMPERATURE),
                max=str(MAX_TEMPERATURE),
            )
        self._check_target(device_id, temperature)
        fixed = self.data[device_id].status.fixed_temperature
        await self._async_heat(device_id, temperature)
        if fixed:
            await self._async_send(
                self.client.turn_on_fixed_temperature, device_id, temperature
            )
        await self.async_refresh()

    async def async_turn_on(self, device_id: str) -> None:
        """Heat the water to the highest temperature."""
        self._check_sabbath_mode(device_id)
        if not self.data[device_id].status.is_heating:
            await self._async_heat(device_id, MAX_TEMPERATURE)
            await self.async_refresh()

    async def async_turn_off(self, device_id: str) -> None:
        """Stop heating and turn off fixed temperature."""
        self._check_sabbath_mode(device_id)
        if await self._async_stop(device_id):
            await self.async_refresh()

    async def _async_stop(self, device_id: str) -> bool:
        """Turn off what is on, and return whether anything was."""
        boiler = self.data[device_id]
        heating, fixed = boiler.status.is_heating, boiler.status.fixed_temperature
        if heating:
            await self._async_send(self.client.turn_off, device_id)
            boiler.update(replace(boiler.status, is_heating=False))
        # It would otherwise stay on and start heating again.
        if fixed:
            await self._async_send(self.client.turn_off_fixed_temperature, device_id)
            boiler.update(replace(boiler.status, fixed_temperature=False))
        self.async_update_listeners()
        return heating or fixed

    async def async_turn_on_showers(self, device_id: str, showers: int) -> None:
        """Heat the water for a number of showers, or change the target to that."""
        self._check_sabbath_mode(device_id)
        boiler = self.data[device_id]
        temperature = boiler.status.shower_temperatures.get(showers)
        if boiler.active_shower == showers or temperature is None:
            return
        if boiler.status.fixed_temperature:
            raise _not_possible("fixed_temperature")
        self._check_target(device_id, temperature)
        # Choose this switch, also if another one has the same temperature.
        await self._async_heat(device_id, temperature)
        boiler.active_shower, boiler.active_target = showers, temperature
        self.async_update_listeners()
        await self.async_refresh()

    async def async_turn_off_showers(self, device_id: str, showers: int) -> None:
        """Stop heating, if it was started for this number of showers."""
        self._check_sabbath_mode(device_id)
        if self.data[device_id].active_shower == showers:
            await self._async_stop(device_id)
            await self.async_refresh()

    async def async_set_fixed_temperature(self, device_id: str, on: bool) -> None:
        """Turn fixed temperature on with the last target, or off."""
        self._check_sabbath_mode(device_id)
        if not on:
            await self._async_send(self.client.turn_off_fixed_temperature, device_id)
        elif (target := self.data[device_id].last_target) is None:
            raise _not_possible("no_target")
        else:
            await self._async_send(
                self.client.turn_on_fixed_temperature, device_id, target
            )
        await self.async_refresh()

    async def async_set_sabbath_mode(self, device_id: str, on: bool) -> None:
        """Turn Sabbath mode on, after stopping everything else, or off."""
        if on:
            await self._async_stop(device_id)
            await self._async_send(self.client.turn_on_sabbath_mode, device_id)
        else:
            await self._async_send(self.client.turn_off_sabbath_mode, device_id)
        await self.async_refresh()


def _login_rejected() -> ConfigEntryAuthFailed:
    """Return the error that asks the user to log in again."""
    return ConfigEntryAuthFailed(
        translation_domain=DOMAIN, translation_key="login_rejected"
    )


def _update_failed(err: DolphinError) -> UpdateFailed:
    """Return the error for a failed update."""
    return UpdateFailed(
        translation_domain=DOMAIN,
        translation_key="update_failed",
        translation_placeholders={"error": str(err)},
    )


def _not_possible(key: str, **placeholders: str) -> ServiceValidationError:
    """Return the error for a command that can't be used now."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders,
    )
