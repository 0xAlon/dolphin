"""Dolphin integration."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .API.dolphin import Dolphin
from .API.exceptions import (
    DolphinError,
    DolphinLoginError,
    DolphinResponseError,
)
from .API.models import User
from .const import CONF_PASSWORD, CONF_USERNAME, DOMAIN, PLATFORMS, unique_id
from .coordinator import UpdateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Dolphin from a config entry."""
    dolphin = Dolphin(async_get_clientsession(hass))
    user = User(entry.data[CONF_USERNAME])
    coordinator = UpdateCoordinator(
        hass, entry, dolphin, user, entry.data[CONF_PASSWORD]
    )

    try:
        await coordinator.async_login()
    except DolphinLoginError as err:
        raise ConfigEntryError("Dolphin rejected the user name or password") from err
    except DolphinError as err:
        raise ConfigEntryNotReady(f"Could not log in to Dolphin: {err}") from err

    try:
        await dolphin.getDevices(user)
        for device in user.device:
            if await _async_has_energy_meter(hass, coordinator, device["deviceName"]):
                coordinator.energy_meters.add(device["deviceName"])
    except DolphinError as err:
        raise ConfigEntryNotReady(f"Could not set up Dolphin: {err}") from err

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def _async_has_energy_meter(
    hass: HomeAssistant, coordinator: UpdateCoordinator, device: str
) -> bool:
    """Return whether the device has an energy meter."""
    # The API has answered "no" for a boiler that has one. Don't let that remove a
    # sensor that already exists.
    if er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, unique_id(device, "electric_current")
    ):
        return True
    try:
        return await coordinator.dolphin.isEnergyMeter(coordinator.user, device)
    except DolphinResponseError as err:
        # Don't block the setup.
        _LOGGER.warning("Could not check for an energy meter: %s", err)
        return False


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload Dolphin config entry."""

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        # Cleanup
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            hass.data.pop(DOMAIN)

    return unload_ok
