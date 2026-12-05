import socket
from typing import Any
import aiohttp
from yarl import URL
import asyncio
import ssl
import certifi
import json
import logging
from .models import User, Device

_LOGGER = logging.getLogger(__name__)


class DolphinApiError(Exception):
    """The Dolphin API returned an error or no data."""


class Dolphin:
    """Main class for handling connections with Dolphin."""

    host: str = "api.dolphinboiler.com"
    request_timeout: float = 10.0
    _device: dict[str, Device] | None = None
    _user: User | None = None

    def __init__(self, session: aiohttp.ClientSession):
        self.session = session

    async def request(
        self, uri: str = "", method: str = "POST", data: dict[str, Any] | None = None
    ) -> Any:
        url = URL.build(scheme="https", host=self.host, path=uri)

        try:
            async with asyncio.timeout(self.request_timeout):
                response = await self.session.request(method, url, data=data)
                response.raise_for_status()
                response_text = await response.text("UTF-8")

            if "getAPIkey" not in url.path:
                return json.loads(response_text)
            return response_text

        except asyncio.TimeoutError:
            _LOGGER.error("Timeout error while requesting %s", uri)
        except aiohttp.ClientError as exception:
            _LOGGER.error("Client error while requesting %s: %s", uri, exception)
        return None

    async def update(self, user: User) -> Device:
        for device in user.device:
            data = {
                "deviceName": device["deviceName"],
                "email": user.email,
                "API_Key": user.api,
            }
            data = await self.request("/HA/V1/getMainScreenData.php", "POST", data)

            # On failure the API answers with only an error, e.g.
            # {"Error": "wifi_timeout"} when the boiler is offline, or
            # {"Error": "Authentication failure"}. Don't treat it as device data.
            if not isinstance(data, dict):
                raise DolphinApiError(
                    f"No data from the Dolphin API for {device['deviceName']}"
                )
            if "Error" in data:
                raise DolphinApiError(
                    f"Dolphin API error for {device['deviceName']}: {data['Error']}"
                )

            if self._device is None:
                self._device = {device["deviceName"]: Device(data)}
            elif device["deviceName"] not in self._device:
                self._device.update({device["deviceName"]: Device(data)})
            else:
                self._device[device["deviceName"]] = self._device[
                    device["deviceName"]
                ].update_from_dict(data)

        return self._device

    async def getAPIKey(self, user: User, password: str) -> User:
        data = {
            "email": user.email,
            "password": password,
        }
        if not (data := await self.request("/HA/V1/getAPIkey.php", "POST", data)):
            pass

        if self._user is None:
            self._user = User(data)

        return self._user

    async def getDevices(self, user: User) -> User:
        data = {
            "email": user.email,
            "API_Key": user.api,
        }
        if not (data := await self.request("/HA/V1//getDevices.php", "POST", data)):
            pass

        self._user.update_from_dict(data)

        return self._user

    async def turnOnManually(self, user: User, temperature: str, deviceName: str):
        data = {
            "deviceName": deviceName,
            "temperature": temperature,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (data := await self.request("/HA/V1/turnOnManually.php", "POST", data)):
            pass

    async def turnOffManually(self, user: User, deviceName: str):
        data = {
            "deviceName": deviceName,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (data := await self.request("/HA/V1/turnOffManually.php", "POST", data)):
            pass

    async def enableShabbat(self, user: User, deviceName: str):
        data = {
            "deviceName": deviceName,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (data := await self.request("/HA/V1/enableShabbat.php", "POST", data)):
            pass

    async def disableShabbat(self, user: User, deviceName: str):
        data = {
            "deviceName": deviceName,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (data := await self.request("/HA/V1/disableShabbat.php", "POST", data)):
            pass

    async def isEnergyMeter(self, user: User, deviceName: str):
        data = {
            "deviceName": deviceName,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (data := await self.request("/HA/V1/isEnergyMeter.php", "POST", data)):
            return 0
        return data["isEnergyMeter"]

    async def turnOnFixedTemperature(
        self, user: User, deviceName: str, temperature: str
    ):
        data = {
            "deviceName": deviceName,
            "temperature": temperature,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (
            data := await self.request("/HA/V1/setFixedTemperature.php", "POST", data)
        ):
            pass

    async def turnOffFixedTemperature(self, user: User, deviceName: str):
        data = {
            "deviceName": deviceName,
            "email": user.email,
            "API_Key": user.api,
        }

        if not (
            data := await self.request(
                "/HA/V1/turnOffFixedTemperature.php", "POST", data
            )
        ):
            pass
