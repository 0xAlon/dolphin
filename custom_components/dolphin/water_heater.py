"""Water heater platform for the Dolphin integration."""

from typing import Any

from homeassistant.components.water_heater import (
    STATE_ELECTRIC,
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DolphinConfigEntry, DolphinCoordinator
from .entity import DolphinTemperatureEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DolphinConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a water heater entity for every boiler."""
    coordinator = entry.runtime_data
    async_add_entities(
        DolphinWaterHeater(coordinator, device_id) for device_id in coordinator.data
    )


class DolphinWaterHeater(DolphinTemperatureEntity, WaterHeaterEntity):
    """A boiler as water heater."""

    _attr_operation_list = [STATE_ELECTRIC, STATE_OFF]  # noqa: RUF012
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.ON_OFF
        # Home Assistant has no on/off button for water heaters, but shows the modes.
        | WaterHeaterEntityFeature.OPERATION_MODE
    )

    def __init__(self, coordinator: DolphinCoordinator, device_id: str) -> None:
        """Create the entity."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = device_id

    @property
    def current_operation(self) -> str:
        """Return whether the boiler is heating."""
        return STATE_ELECTRIC if self.boiler.status.is_heating else STATE_OFF

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start heating."""
        await self.coordinator.async_turn_on(self.device_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop heating."""
        await self.coordinator.async_turn_off(self.device_id)

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Start or stop heating."""
        if operation_mode == STATE_OFF:
            await self.async_turn_off()
        else:
            await self.async_turn_on()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Heat to a temperature."""
        await self.coordinator.async_set_temperature(
            self.device_id, kwargs[ATTR_TEMPERATURE]
        )
