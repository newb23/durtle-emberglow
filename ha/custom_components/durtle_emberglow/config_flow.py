"""Config flow for Durtle Emberglow."""
from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResult

from .const import CONF_API_KEY, DEFAULT_NAME, DEFAULT_PORT, DOMAIN

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default="localhost"): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
        vol.Optional(CONF_API_KEY, default=""): str,
    }
)


class EmberglowConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Durtle Emberglow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = f"http://{user_input[CONF_HOST]}:{user_input[CONF_PORT]}"
            try:
                await self._probe(base_url, user_input.get(CONF_API_KEY, ""))
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=DEFAULT_NAME,
                    data={**user_input},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
        )

    @staticmethod
    async def _probe(base_url: str, api_key: str) -> None:
        headers = {"X-Api-Key": api_key} if api_key else {}
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{base_url}/healthz", headers=headers, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"healthz HTTP {resp.status}")
                body = await resp.json()
                if body.get("app") != "Durtle Emberglow":
                    raise RuntimeError("unexpected app identity")
