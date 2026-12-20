"""The Durtle Emberglow integration.

Durtle Emberglow is an unofficial third-party companion for WaniKani.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_API_KEY, CONF_BASE_URL, DEFAULT_PORT, DOMAIN, PLATFORMS
from .coordinator import EmberglowCoordinator

type EmberglowConfigEntry = ConfigEntry[EmberglowCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: EmberglowConfigEntry) -> bool:
    """Set up Durtle Emberglow from a config entry."""
    host = entry.data.get(CONF_HOST, "localhost")
    port = entry.data.get(CONF_PORT, DEFAULT_PORT)
    base_url = entry.data.get(CONF_BASE_URL) or f"http://{host}:{port}"
    api_key = entry.data.get(CONF_API_KEY, "")

    coordinator = EmberglowCoordinator(hass, base_url=base_url, api_key=api_key)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:  # noqa: BLE001
        raise ConfigEntryNotReady(f"cannot reach Durtle Emberglow at {base_url}: {err}") from err

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EmberglowConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
