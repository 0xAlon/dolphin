"""Constants for the Dolphin integration."""

from datetime import timedelta

from homeassistant.util import slugify

DOMAIN = "dolphin"
CONF_USERNAME = "Username"
CONF_PASSWORD = "Password"
UPDATE_INTERVAL = timedelta(seconds=30)
LOGIN_RETRY_INTERVAL = timedelta(minutes=15)
MAX_SHOWERS = 6
PLATFORMS = ["switch", "sensor", "climate"]


def object_id(device: str, key: str) -> str:
    """Return the entity ID of a device's entity, without the domain."""
    return slugify(f"{device}_{key}".lower())


def unique_id(device: str, key: str) -> str:
    """Return the unique ID of a switch or sensor.

    The "dolphin." prefix looks like an entity ID, but Home Assistant has stored
    it since the first release. Changing it would create new entities.
    """
    return f"{DOMAIN}.{object_id(device, key)}"
