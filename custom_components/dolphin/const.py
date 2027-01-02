"""Constants for the Dolphin integration."""

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform
from homeassistant.util import slugify

DOMAIN: Final = "dolphin"
CLIMATE_GUIDE_URL: Final = (
    "https://github.com/0xAlon/dolphin#moving-from-climate-to-water-heater"
)
# These are stored in existing config entries, so they can't be changed.
CONF_USERNAME: Final = "Username"
CONF_PASSWORD: Final = "Password"

UPDATE_INTERVAL: Final = timedelta(seconds=30)
PLATFORMS: Final = [
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.WATER_HEATER,
]

MAX_SHOWERS: Final = 6
# Dolphin accepts lower targets, but then heats to the maximum instead.
MIN_TEMPERATURE: Final = 30
MAX_TEMPERATURE: Final = 71


def object_id(device_id: str, key: str) -> str:
    """Return the entity ID of a boiler's entity, without the domain."""
    return slugify(f"{device_id}_{key}".lower())


def unique_id(device_id: str, key: str) -> str:
    """Return the unique ID of a switch or sensor.

    The "dolphin." prefix looks like an entity ID, but Home Assistant has stored
    it since the first release. Changing it would create new entities.
    """
    return f"{DOMAIN}.{object_id(device_id, key)}"
