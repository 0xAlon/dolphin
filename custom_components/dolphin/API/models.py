"""Data returned by the Dolphin API."""

import math
from typing import Any


def to_number(value: Any) -> float | None:
    """Return a number from a number or numeric text, or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    try:
        number = float(str(value))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


class User:
    """Object holding all information of Dolphin user."""

    def __init__(
        self,
        email: str,
        api: str | None = None,
        device: list[dict[str, Any]] | None = None,
    ) -> None:
        self.email = email
        self.api = api
        self.device: list[dict[str, Any]] = device or []


class Device:
    """Object holding all information of Dolphin device."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.online: bool = True
        self.power: bool = False
        self.energy: float = 0
        self.temperature: float | None = None
        self.targetTemperature: float | None = None
        self.showerTemperature: list[dict[str, Any]] | None = None
        self.shabbat: bool = False
        self.fixedTemperature: bool = False
        self.estimatedTargetTime: str | None = None
        self.update_from_dict(data)

    def update_from_dict(self, data: dict[str, Any]) -> "Device":
        """Update from a Dolphin API response. Missing fields keep their value."""
        if _power := data.get("Power"):
            self.power = _power == "ON"

        self.energy = to_number(data.get("Energy")) or 0

        # Zero and below mean that there is no reading.
        if (_temperature := to_number(data.get("Temperature"))) is not None:
            self.temperature = _temperature if _temperature > 0 else None

        if _targetTemperature := to_number(data.get("targetTemperature")):
            self.targetTemperature = (
                _targetTemperature if _targetTemperature > 0 else 20
            )

        if _showerTemperature := data.get("showerTemperature"):
            self.showerTemperature = _showerTemperature

        # Only sent while Sabbath mode is on.
        self.shabbat = data.get("Shabbat") == "ON"

        if _fixedTemperature := data.get("fixedTemperature"):
            self.fixedTemperature = _fixedTemperature == "ON"

        # A local time such as "04:38", only sent while the boiler is heating.
        self.estimatedTargetTime = data.get("estimatedTargetTime") or None

        return self

    def shower_temperature(self, showers: int) -> float | None:
        """Return the temperature needed for a number of showers."""
        if not self.showerTemperature or len(self.showerTemperature) < showers:
            return None
        return to_number(self.showerTemperature[showers - 1].get("temp"))
