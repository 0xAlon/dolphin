"""Switch platform for the Dolphin integration."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MAX_SHOWERS, object_id, unique_id
from .coordinator import DolphinConfigEntry, DolphinCoordinator
from .entity import DolphinEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DolphinConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches of every boiler."""
    coordinator = entry.runtime_data
    entities: list[DolphinSwitch] = []
    for device_id in coordinator.data:
        entities.append(SabbathModeSwitch(coordinator, device_id, "sabbath_mode"))
        entities.append(
            FixedTemperatureSwitch(coordinator, device_id, "fixed_temperature")
        )
        entities.extend(
            ShowerSwitch(coordinator, device_id, showers)
            for showers in range(1, MAX_SHOWERS + 1)
        )
    async_add_entities(entities)


class DolphinSwitch(DolphinEntity, SwitchEntity):
    """Switch of a boiler."""

    def __init__(
        self, coordinator: DolphinCoordinator, device_id: str, key: str
    ) -> None:
        """Create the switch."""
        super().__init__(coordinator, device_id)
        self._attr_translation_key = key
        self._attr_unique_id = unique_id(device_id, key)
        self.entity_id = f"switch.{object_id(device_id, key)}"


class ShowerSwitch(DolphinSwitch):
    """Heat the water for a number of showers."""

    def __init__(
        self, coordinator: DolphinCoordinator, device_id: str, showers: int
    ) -> None:
        """Create the switch."""
        super().__init__(coordinator, device_id, f"drop{showers}")
        self._showers = showers

    @property
    def available(self) -> bool:
        """Return whether Dolphin has a temperature for this number of showers."""
        return (
            super().available
            and self._showers in self.boiler.status.shower_temperatures
        )

    @property
    def is_on(self) -> bool:
        """Return whether the water is heated for this number of showers."""
        return self.boiler.active_shower == self._showers

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the temperature that is needed."""
        return {
            "shower_temperature": self.boiler.status.shower_temperatures.get(
                self._showers
            )
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start heating, or change the target."""
        await self.coordinator.async_turn_on_showers(self.device_id, self._showers)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop heating."""
        await self.coordinator.async_turn_off_showers(self.device_id, self._showers)


class SabbathModeSwitch(DolphinSwitch):
    """Sabbath mode, which blocks the other controls."""

    @property
    def is_on(self) -> bool:
        """Return whether Sabbath mode is on."""
        return self.boiler.status.sabbath_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn Sabbath mode on."""
        await self.coordinator.async_set_sabbath_mode(self.device_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn Sabbath mode off."""
        await self.coordinator.async_set_sabbath_mode(self.device_id, False)


class FixedTemperatureSwitch(DolphinSwitch):
    """Keep the water at the last target temperature."""

    @property
    def is_on(self) -> bool:
        """Return whether fixed temperature is on."""
        return self.boiler.status.fixed_temperature

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn fixed temperature on."""
        await self.coordinator.async_set_fixed_temperature(self.device_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn fixed temperature off."""
        await self.coordinator.async_set_fixed_temperature(self.device_id, False)
