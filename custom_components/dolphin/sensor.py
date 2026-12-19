"""Sensor platform for the Dolphin integration."""

import logging
from datetime import datetime, timedelta

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, object_id, unique_id
from .coordinator import UpdateCoordinator
from .entity import DolphinEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: UpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[Entity] = []

    for device in coordinator.data:
        if device in coordinator.energy_meters:
            entities.append(
                PowerSensor(hass=hass, coordinator=coordinator, device=device)
            )
        entities.append(
            EstimatedTimeSensor(hass=hass, coordinator=coordinator, device=device)
        )

    async_add_entities(entities)


class PowerSensor(DolphinEntity, SensorEntity):
    """Sensor for the electric current."""

    _attr_device_class = SensorDeviceClass.CURRENT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE

    def __init__(self, hass, coordinator, device):
        super().__init__(coordinator)
        self._hass = hass
        self._device = device
        self._coordinator = coordinator
        self._attr_unique_id = unique_id(device, "electric_current")
        self.entity_id = f"sensor.{object_id(device, 'electric_current')}"

    @property
    def name(self):
        return "Electric current"

    @property
    def icon(self):
        return "mdi:lightning-bolt"

    @property
    def native_value(self):
        return self._coordinator.data[self._device].energy

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)


def as_timestamp(clock: str | None) -> datetime | None:
    """Return the moment closest to now with this local time.

    The API sends "04:38" without a date. Heating never takes half a day, so the
    closest one is right, also around midnight or when heating takes longer.
    """
    if clock is None or (time := dt_util.parse_time(clock)) is None:
        return None
    now = dt_util.now()
    moment = datetime.combine(now.date(), time, now.tzinfo)
    if moment - now > timedelta(hours=12):
        return moment - timedelta(days=1)
    if now - moment > timedelta(hours=12):
        return moment + timedelta(days=1)
    return moment


class EstimatedTimeSensor(DolphinEntity, SensorEntity):
    """Sensor for estimated target time."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, hass, coordinator, device):
        super().__init__(coordinator)
        self._hass = hass
        self._device = device
        self._coordinator = coordinator
        self._attr_unique_id = unique_id(device, "estimated_target_time")
        self.entity_id = f"sensor.{object_id(device, 'estimated_target_time')}"

    @property
    def name(self):
        return "Estimated target time"

    @property
    def icon(self):
        return "mdi:timer-sand"

    @property
    def native_value(self):
        """Return the estimated time, or unknown when the boiler is not heating."""
        data = self._coordinator.data[self._device]
        return as_timestamp(data.estimatedTargetTime) if data.power else None

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)
