"""Dolphin integration."""

import logging

from homeassistant.core import HomeAssistant

from .const import CONF_USERNAME, DOMAIN, PLATFORMS
from .coordinator import DolphinConfigEntry, DolphinCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: DolphinConfigEntry) -> bool:
    """Set up an account."""
    coordinator = DolphinCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DolphinConfigEntry) -> bool:
    """Unload an account."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: DolphinConfigEntry) -> bool:
    """Add the account as unique ID to entries from version 1.

    Only the minor version changes, so going back to version 1 still works.
    """
    if entry.minor_version < 2:
        account = entry.data[CONF_USERNAME].strip().lower()
        if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, account):
            _LOGGER.warning("The same Dolphin account was added more than once")
            hass.config_entries.async_update_entry(entry, minor_version=2)
        else:
            hass.config_entries.async_update_entry(
                entry, unique_id=account, minor_version=2
            )
    return True
