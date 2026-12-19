"""Climate platform for the Dolphin integration."""

import logging
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import UpdateCoordinator
from .entity import DolphinEntity

OPERATION_LIST = [HVACMode.HEAT, HVACMode.OFF]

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
        entities.append(
            DolphinWaterHeater(hass=hass, coordinator=coordinator, device=device)
        )

    async_add_entities(entities)


class DolphinWaterHeater(DolphinEntity, ClimateEntity):
    _attr_hvac_modes = OPERATION_LIST
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )

    def __init__(self, hass, coordinator, device):
        super().__init__(coordinator)
        self._device = device
        self._hass = hass

        self._unit = UnitOfTemperature.CELSIUS
        self._current_temperature = None
        self._attr_target_temperature_step = 1

        self._attr_max_temp = 71
        self._attr_min_temp = 20

        self._attr_hvac_mode = HVACMode.OFF
        self._coordinator = coordinator

        self._name = coordinator.device_name(device)

        self._available = True

    @property
    def name(self):
        """Return the device name."""
        return self._name

    @property
    def unique_id(self):
        return f"climate.{self._device.lower()}"

    @property
    def icon(self):
        return "mdi:water-boiler"

    @property
    def temperature_unit(self):
        """Return the unit of measurement."""
        return self._unit

    @property
    def current_temperature(self):
        """Return the sensor temperature."""
        return self._coordinator.data[self._device].temperature

    @property
    def target_temperature(self):
        """Return the temperature we try to reach."""
        return (
            self._coordinator.data[self._device].targetTemperature
            if self._coordinator.data[self._device].power
            else 0
        )

    @property
    def target_temperature_step(self):
        return self._attr_target_temperature_step

    @property
    def hvac_mode(self) -> HVACMode:
        """Return current operation."""
        return (
            HVACMode.HEAT
            if self._coordinator.data[self._device].power
            else HVACMode.OFF
        )

    @property
    def min_temp(self):
        """Return the minimum temperature."""
        return self._attr_min_temp

    @property
    def max_temp(self):
        """Return the maximum temperature."""
        return self._attr_max_temp

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)

    @property
    def extra_state_attributes(self):
        """Return the state attributes."""
        return {
            "estimated_target_time": self._coordinator.data[
                self._device
            ].estimatedTargetTime
        }

    async def async_turn_on(self) -> None:
        """Turn the entity on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        """Turn the entity off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set temperature."""
        self._coordinator.check_sabbath_mode(self._device)
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return

        data = self._coordinator.data[self._device]
        if data.temperature is not None and temperature < data.temperature:
            _LOGGER.warning(
                "Not heating %s: the target of %s°C is below the water temperature"
                " of %s°C",
                self.entity_id,
                temperature,
                data.temperature,
            )
            return

        await self._coordinator.async_send(
            self._coordinator.dolphin.turnOnManually, temperature, self._device
        )
        if data.fixedTemperature:
            await self._coordinator.async_send(
                self._coordinator.dolphin.turnOnFixedTemperature,
                self._device,
                temperature,
            )

        await self._coordinator.async_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set HVAC mode."""
        self._coordinator.check_sabbath_mode(self._device)
        data = self._coordinator.data[self._device]
        dolphin = self._coordinator.dolphin

        if hvac_mode == HVACMode.OFF:
            if not data.power and not data.fixedTemperature:
                return
            await self._coordinator.async_stop_heating(self._device)
        elif not data.power:
            await self._coordinator.async_send(
                dolphin.turnOnManually, self._attr_max_temp, self._device
            )
        else:
            return

        await self._coordinator.async_refresh()
