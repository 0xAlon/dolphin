"""Sensor platform for the Dolphin integration."""

from datetime import datetime, time, timedelta

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import object_id, unique_id
from .coordinator import DolphinConfigEntry, DolphinCoordinator
from .entity import DolphinEntity

# The coordinator gets the data, and sensors send nothing.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DolphinConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of every boiler."""
    coordinator = entry.runtime_data
    entities: list[DolphinSensor] = []
    for device_id, boiler in coordinator.data.items():
        entities.append(
            EstimatedTimeSensor(coordinator, device_id, "estimated_target_time")
        )
        if boiler.has_energy_meter:
            entities.append(CurrentSensor(coordinator, device_id, "electric_current"))
    async_add_entities(entities)


def as_timestamp(clock: time | None) -> datetime | None:
    """Return the moment closest to now with this local time.

    The API sends a time without a date. Heating never takes half a day, so the
    closest one is right, also around midnight or when heating takes longer.
    """
    if clock is None:
        return None
    now = dt_util.now()
    moment = datetime.combine(now.date(), clock, now.tzinfo)
    if moment - now > timedelta(hours=12):
        return moment - timedelta(days=1)
    if now - moment > timedelta(hours=12):
        return moment + timedelta(days=1)
    return moment


class DolphinSensor(DolphinEntity, SensorEntity):
    """Sensor of a boiler."""

    def __init__(
        self, coordinator: DolphinCoordinator, device_id: str, key: str
    ) -> None:
        """Create the sensor."""
        super().__init__(coordinator, device_id)
        self._attr_translation_key = key
        self._attr_unique_id = unique_id(device_id, key)
        self.entity_id = f"sensor.{object_id(device_id, key)}"


class CurrentSensor(DolphinSensor):
    """Electric current."""

    _attr_device_class = SensorDeviceClass.CURRENT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE

    @property
    def native_value(self) -> float:
        """Return the current. Whole numbers stay "0" instead of "0.0"."""
        current = self.boiler.status.current or 0
        return int(current) if current == int(current) else current


class EstimatedTimeSensor(DolphinSensor):
    """When the water will reach the target."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        """Return the estimated time while heating."""
        status = self.boiler.status
        return as_timestamp(status.estimated_end_time) if status.is_heating else None
