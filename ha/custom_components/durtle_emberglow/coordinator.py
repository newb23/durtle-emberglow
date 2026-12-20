"""Data update coordinator for Durtle Emberglow."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)

API_VERSION = "v1"


class EmberglowCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the Durtle Emberglow container and merges its snapshots."""

    def __init__(self, hass: HomeAssistant, *, base_url: str, api_key: str = "") -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._session: aiohttp.ClientSession | None = None

    async def _request(self, path: str) -> dict[str, Any]:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["X-Api-Key"] = self.api_key
        url = f"{self.base_url}/api/{API_VERSION}/{path}"
        async with self._session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                raise UpdateFailed(f"GET {url} returned HTTP {resp.status}")
            return await resp.json()

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            summary, user = await asyncio.gather(
                self._request("summary"), self._request("user")
            )
        except UpdateFailed:
            raise
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"error talking to Durtle Emberglow: {err}") from err

        return {"summary": summary, "user": user}

    async def async_close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
