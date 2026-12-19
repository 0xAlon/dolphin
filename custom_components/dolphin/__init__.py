"""Dolphin integration."""

import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import CLIMATE_GUIDE_URL, CONF_USERNAME, DOMAIN, PLATFORMS
from .coordinator import DolphinConfigEntry, DolphinCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: DolphinConfigEntry) -> bool:
    """Set up an account."""
    coordinator = DolphinCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_update_climate_issue(hass, entry)
    return True


@callback
def _async_update_climate_issue(hass: HomeAssistant, entry: DolphinConfigEntry) -> None:
    """Tell users of the deprecated climate entity about its replacement."""
    issue_id = f"climate_deprecated_{entry.entry_id}"
    entities = [
        item.entity_id
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if item.domain == "climate" and not item.disabled
    ]
    if not entities:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        learn_more_url=CLIMATE_GUIDE_URL,
        severity=ir.IssueSeverity.WARNING,
        translation_key="climate_deprecated",
        translation_placeholders={"entities": ", ".join(entities)},
    )


async def async_remove_entry(hass: HomeAssistant, entry: DolphinConfigEntry) -> None:
    """Remove the notice together with the account."""
    ir.async_delete_issue(hass, DOMAIN, f"climate_deprecated_{entry.entry_id}")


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
