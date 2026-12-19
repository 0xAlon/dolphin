"""Switch platform for the Dolphin integration."""

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity import DeviceInfo, Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_SHOWERS, object_id, unique_id
from .coordinator import UpdateCoordinator
from .entity import DolphinEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Dolphin switch based on a config entry."""
    coordinator: UpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[Entity] = []

    for device in coordinator.data:
        entities.append(
            ShabbatSwitch(hass=hass, coordinator=coordinator, device=device)
        )
        entities.append(
            FixedTemperature(hass=hass, coordinator=coordinator, device=device)
        )
        for switch in range(1, MAX_SHOWERS + 1):
            entities.append(
                DropSwitch(
                    hass=hass, coordinator=coordinator, index=switch, device=device
                )
            )

    async_add_entities(entities)


class DropSwitch(DolphinEntity, SwitchEntity):
    """Heat the water for a number of showers."""

    def __init__(self, hass, coordinator, index, device):
        super().__init__(coordinator)
        self._hass = hass
        self._id = index
        self._coordinator = coordinator
        self._device = device
        self._attr_unique_id = unique_id(device, f"drop{index}")
        self.entity_id = f"switch.{object_id(device, f'drop{index}')}"

    @property
    def name(self):
        temperature = self._coordinator.data[self._device].shower_temperature(self._id)
        return (
            f"{self._id} Shower - {temperature}°C"
            if self._id == 1
            else f"{self._id} Showers - {temperature}°C"
        )

    @property
    def icon(self):
        return "mdi:shower"

    @property
    def available(self):
        """Return availability."""
        data = self._coordinator.data[self._device]
        return super().available and data.shower_temperature(self._id) is not None

    @property
    def is_on(self):
        active = self._coordinator.active_shower.get(self._device)
        return active is not None and active[0] == self._id

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Heat the water for this number of showers.

        While the boiler is heating, this changes the target temperature.
        """
        self._coordinator.check_sabbath_mode(self._device)
        data = self._coordinator.data[self._device]
        temperature = data.shower_temperature(self._id)

        if self.is_on or temperature is None:
            return
        if data.fixedTemperature:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="fixed_temperature"
            )
        if data.temperature is not None and data.temperature > temperature:
            _LOGGER.warning(
                "Not heating for %s: the water is already at %s°C",
                self.entity_id,
                data.temperature,
            )
            return

        await self._coordinator.async_send(
            self._coordinator.dolphin.turnOnManually, temperature, self._device
        )
        data.power = True
        data.targetTemperature = temperature
        # Also turns off the switch that was on before.
        self._coordinator.active_shower[self._device] = (self._id, temperature)
        self._coordinator.async_update_listeners()
        await self._coordinator.async_refresh()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop heating."""
        self._coordinator.check_sabbath_mode(self._device)
        # Don't stop heating that was started in another way.
        if not self.is_on:
            return
        await self._coordinator.async_send(
            self._coordinator.dolphin.turnOffManually, self._device
        )
        self._coordinator.active_shower.pop(self._device, None)
        self._coordinator.data[self._device].power = False
        self._coordinator.async_update_listeners()
        await self._coordinator.async_refresh()
        self.async_write_ha_state()


class ShabbatSwitch(DolphinEntity, SwitchEntity):
    def __init__(self, hass, coordinator, device):
        super().__init__(coordinator)
        self._hass = hass
        self._coordinator = coordinator
        self._device = device
        self._attr_unique_id = unique_id(device, "sabbath_mode")
        self.entity_id = f"switch.{object_id(device, 'sabbath_mode')}"

    @property
    def name(self):
        return "Sabbath mode"

    @property
    def icon(self):
        return "mdi:star-david"

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)

    @property
    def is_on(self):
        return self._coordinator.data[self._device].shabbat

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn Sabbath mode on, after turning the other switches off.

        They are then still off when Sabbath mode ends.
        """
        await self._coordinator.async_stop_heating(self._device)
        await self._coordinator.async_send(
            self._coordinator.dolphin.enableShabbat, self._device
        )
        self._coordinator.data[self._device].shabbat = True
        await self._coordinator.async_refresh()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn Sabbath mode off."""
        await self._coordinator.async_send(
            self._coordinator.dolphin.disableShabbat, self._device
        )
        self._coordinator.data[self._device].shabbat = False
        await self._coordinator.async_refresh()
        self.async_write_ha_state()


class FixedTemperature(DolphinEntity, SwitchEntity):
    def __init__(self, hass, coordinator, device):
        super().__init__(coordinator)
        self._hass = hass
        self._coordinator = coordinator
        self._device = device
        self._attr_unique_id = unique_id(device, "fixed_temperature")
        self.entity_id = f"switch.{object_id(device, 'fixed_temperature')}"

    @property
    def name(self):
        return "Fixed temperature"

    @property
    def icon(self):
        return "mdi:home-thermometer-outline"

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return self._coordinator.device_info(self._device)

    @property
    def is_on(self):
        return self._coordinator.data[self._device].fixedTemperature

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Keep the water at the current target temperature."""
        self._coordinator.check_sabbath_mode(self._device)
        temperature = self._coordinator.data[self._device].targetTemperature
        if temperature is None:
            _LOGGER.warning(
                "Not turning on %s: the boiler has no target temperature yet",
                self.entity_id,
            )
            return

        await self._coordinator.async_send(
            self._coordinator.dolphin.turnOnFixedTemperature, self._device, temperature
        )
        self._coordinator.data[self._device].fixedTemperature = True
        await self._coordinator.async_refresh()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop keeping the water at a temperature."""
        self._coordinator.check_sabbath_mode(self._device)
        await self._coordinator.async_send(
            self._coordinator.dolphin.turnOffFixedTemperature, self._device
        )
        self._coordinator.data[self._device].fixedTemperature = False
        await self._coordinator.async_refresh()
        self.async_write_ha_state()
