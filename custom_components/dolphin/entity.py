"""Base entity for the Dolphin integration."""

from homeassistant.components.climate import ClimateEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MAX_TEMPERATURE, MIN_TEMPERATURE
from .coordinator import Boiler, DolphinCoordinator


class DolphinEntity(CoordinatorEntity[DolphinCoordinator]):
    """Entity of one boiler."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DolphinCoordinator, device_id: str) -> None:
        """Create the entity."""
        super().__init__(coordinator)
        self.device_id = device_id
        nickname = self.boiler.device.nickname
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name="Dolphin" if nickname is None else nickname,
        )

    @property
    def boiler(self) -> Boiler:
        """Return the boiler."""
        return self.coordinator.data[self.device_id]

    @property
    def available(self) -> bool:
        """Return whether Dolphin can be reached and this boiler is online."""
        return super().available and self.boiler.online


class DolphinTemperatureEntity(DolphinEntity):
    """What the climate and water heater entities have in common."""

    _attr_name = None
    _attr_translation_key = "boiler"
    _attr_max_temp: float = MAX_TEMPERATURE
    _attr_min_temp: float = MIN_TEMPERATURE
    _attr_target_temperature_step: float | None = 1

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit that Dolphin uses."""
        return UnitOfTemperature.CELSIUS

    @property
    def native_current_temperature(self) -> float | None:
        """Return the water temperature."""
        return self.boiler.status.temperature

    @property
    def native_target_temperature(self) -> float | None:
        """Return the target while heating."""
        status = self.boiler.status
        return status.target_temperature if status.is_heating else None

    # Home Assistant before 2026.11 only knows the old names, and later versions log
    # a warning about them.
    if not hasattr(ClimateEntity, "native_current_temperature"):
        temperature_unit = native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature
