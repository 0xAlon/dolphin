"""Base entity for the Dolphin integration."""

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import UpdateCoordinator


class DolphinEntity(CoordinatorEntity[UpdateCoordinator]):
    """Entity of one boiler."""

    _device: str

    @property
    def available(self) -> bool:
        """Return whether Dolphin can be reached and this boiler is online."""
        return super().available and self.coordinator.data[self._device].online
