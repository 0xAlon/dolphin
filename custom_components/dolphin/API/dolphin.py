"""Client for the Dolphin API."""

import asyncio
import json
import logging
from typing import Any

import aiohttp
from yarl import URL

from .exceptions import (
    DolphinAuthError,
    DolphinConnectionError,
    DolphinLoginError,
    DolphinResponseError,
)
from .models import Device, User

_LOGGER = logging.getLogger(__name__)

AUTH_FAILURE = "Authentication failure"
LOGIN_FAILED = "failed"


class Dolphin:
    """Main class for handling connections with Dolphin."""

    host: str = "api.dolphinboiler.com"
    request_timeout: float = 10.0

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self.session = session
        self._device: dict[str, Device] = {}

    async def request(
        self, uri: str = "", method: str = "POST", data: dict[str, Any] | None = None
    ) -> str:
        """Send a request and return the response text."""
        url = URL.build(scheme="https", host=self.host, path=uri)

        try:
            async with asyncio.timeout(self.request_timeout):
                response = await self.session.request(method, url, data=data)
                response.raise_for_status()
                return await response.text("UTF-8")
        except TimeoutError as err:
            raise DolphinConnectionError(f"Timeout while requesting {uri}") from err
        except aiohttp.ClientResponseError as err:
            raise DolphinResponseError(f"HTTP {err.status} from {uri}") from err
        except aiohttp.ClientError as err:
            raise DolphinConnectionError(f"Could not request {uri}: {err}") from err
        except UnicodeDecodeError as err:
            raise DolphinResponseError(f"Unreadable response from {uri}") from err

    async def _request_json(self, uri: str, data: dict[str, Any]) -> Any:
        """Send a request and return the decoded JSON response."""
        text = await self.request(uri, "POST", data)
        try:
            result = json.loads(text)
        except ValueError as err:
            raise DolphinResponseError(f"Invalid JSON from {uri}") from err

        # The API reports errors with HTTP 200 and an "Error" field.
        if isinstance(result, dict) and (error := result.get("Error")):
            if error == AUTH_FAILURE:
                raise DolphinAuthError(f"API key rejected by {uri}")
            raise DolphinResponseError(f"Error from {uri}: {error}")
        return result

    @staticmethod
    def _credentials(user: User) -> dict[str, Any]:
        """Return the fields that identify the user."""
        if user.api is None:
            raise DolphinAuthError("Not logged in")
        return {"email": user.email, "API_Key": user.api}

    async def update(self, user: User) -> dict[str, Device]:
        """Return the state of every device of the user.

        A device that the API reports an error for, such as "wifi_timeout", is marked
        as offline. If that happens for all of them, the error is raised.
        """
        errors: dict[str, DolphinResponseError] = {}
        for device in user.device:
            name = device["deviceName"]
            try:
                data = await self._request_json(
                    "/HA/V1/getMainScreenData.php",
                    {"deviceName": name, **self._credentials(user)},
                )
                if not isinstance(data, dict):
                    raise DolphinResponseError("Unexpected device data")
            except DolphinResponseError as err:
                errors[name] = err
                continue

            if name in self._device:
                self._device[name].update_from_dict(data)
                if not self._device[name].online:
                    _LOGGER.info("Boiler %s is online again", name)
                    self._device[name].online = True
            else:
                self._device[name] = Device(data)

        if errors and len(errors) == len(user.device):
            raise next(iter(errors.values()))

        for name, error in errors.items():
            offline = self._device.setdefault(name, Device({}))
            if offline.online:
                _LOGGER.info("Boiler %s is offline: %s", name, error)
                offline.online = False

        # Boilers that were removed from the account.
        current = {device["deviceName"] for device in user.device}
        for name, known in self._device.items():
            if name not in current:
                known.online = False

        return self._device

    async def getAPIKey(self, user: User, password: str) -> User:
        """Log in and store the API key on the user.

        Every login gives a new key. The previous ones keep working.
        """
        key = await self.request(
            "/HA/V1/getAPIkey.php", "POST", {"email": user.email, "password": password}
        )
        if key.strip() == LOGIN_FAILED:
            raise DolphinLoginError("Login rejected")
        if not key.strip():
            raise DolphinResponseError("Empty API key")

        user.api = key
        return user

    async def getDevices(self, user: User) -> User:
        """Load the devices of the user."""
        devices = await self._request_json(
            "/HA/V1//getDevices.php", self._credentials(user)
        )
        if not isinstance(devices, list) or not all(
            isinstance(device, dict) and device.get("deviceName") for device in devices
        ):
            raise DolphinResponseError("Unexpected device list")

        user.device = devices
        return user

    async def turnOnManually(
        self, user: User, temperature: float, deviceName: str
    ) -> None:
        """Heat the water to a temperature."""
        await self._request_json(
            "/HA/V1/turnOnManually.php",
            {
                "deviceName": deviceName,
                "temperature": temperature,
                **self._credentials(user),
            },
        )

    async def turnOffManually(self, user: User, deviceName: str) -> None:
        """Stop heating."""
        await self._request_json(
            "/HA/V1/turnOffManually.php",
            {"deviceName": deviceName, **self._credentials(user)},
        )

    async def enableShabbat(self, user: User, deviceName: str) -> None:
        """Turn Sabbath mode on."""
        await self._request_json(
            "/HA/V1/enableShabbat.php",
            {"deviceName": deviceName, **self._credentials(user)},
        )

    async def disableShabbat(self, user: User, deviceName: str) -> None:
        """Turn Sabbath mode off."""
        await self._request_json(
            "/HA/V1/disableShabbat.php",
            {"deviceName": deviceName, **self._credentials(user)},
        )

    async def isEnergyMeter(self, user: User, deviceName: str) -> bool:
        """Return whether the device measures its electric current."""
        data = await self._request_json(
            "/HA/V1/isEnergyMeter.php",
            {"deviceName": deviceName, **self._credentials(user)},
        )
        if not isinstance(data, dict):
            raise DolphinResponseError("Unexpected energy meter data")
        return str(data.get("isEnergyMeter")) == "1"

    async def turnOnFixedTemperature(
        self, user: User, deviceName: str, temperature: float
    ) -> None:
        """Keep the water at a temperature."""
        await self._request_json(
            "/HA/V1/setFixedTemperature.php",
            {
                "deviceName": deviceName,
                "temperature": temperature,
                **self._credentials(user),
            },
        )

    async def turnOffFixedTemperature(self, user: User, deviceName: str) -> None:
        """Stop keeping the water at a temperature."""
        await self._request_json(
            "/HA/V1/turnOffFixedTemperature.php",
            {"deviceName": deviceName, **self._credentials(user)},
        )
