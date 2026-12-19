"""Climate platform for the Dolphin integration."""

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE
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
    """Add a climate entity for every boiler."""
    coordinator = entry.runtime_data
    async_add_entities(
        DolphinClimate(coordinator, device_id) for device_id in coordinator.data
    )


class DolphinClimate(DolphinTemperatureEntity, ClimateEntity):
    """A boiler as climate entity, the way it was in version 1.

    Deprecated: the water heater entity replaces it. Only installations that already
    have this entity still get it enabled.
    """

    _attr_entity_registry_enabled_default = False
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]  # noqa: RUF012
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )

    def __init__(self, coordinator: DolphinCoordinator, device_id: str) -> None:
        """Create the entity."""
        super().__init__(coordinator, device_id)
        # Stored since the first release. Changing it would create a new entity.
        self._attr_unique_id = f"climate.{device_id.lower()}"

    @property
    def hvac_mode(self) -> HVACMode:
        """Return whether the boiler is heating."""
        return HVACMode.HEAT if self.boiler.status.is_heating else HVACMode.OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the estimated time as text."""
        end = self.boiler.status.estimated_end_time
        return {"estimated_target_time": end and end.strftime("%H:%M")}

    async def async_turn_on(self) -> None:
        """Start heating."""
        await self.coordinator.async_turn_on(self.device_id)

    async def async_turn_off(self) -> None:
        """Stop heating."""
        await self.coordinator.async_turn_off(self.device_id)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Start or stop heating."""
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
        else:
            await self.async_turn_on()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Heat to a temperature."""
        await self.coordinator.async_set_temperature(
            self.device_id, kwargs[ATTR_TEMPERATURE]
        )
