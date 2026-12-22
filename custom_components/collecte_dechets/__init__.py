"""Collecte des déchets : calendrier Collect'iV (SMICTOM d'Alsace Centrale…)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import CollecteCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]

type CollecteConfigEntry = ConfigEntry[CollecteCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: CollecteConfigEntry) -> bool:
    coordinator = CollecteCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    coordinator.known_streams = set(coordinator.data.streams)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start_clock()
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CollecteConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
