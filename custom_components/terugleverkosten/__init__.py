"""Terugleverkosten 2027: wat je teruggeleverde stroom waard is als het salderen stopt."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import TerugCoordinator, TerugEntry

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: TerugEntry) -> bool:
    coordinator = TerugCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    await coordinator.begin_met_tellen()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TerugEntry) -> bool:
    gelukt = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if gelukt:
        await entry.runtime_data.stop()
    return gelukt


async def async_remove_entry(hass: HomeAssistant, entry: TerugEntry) -> None:
    await TerugCoordinator(hass, entry).ruim_op()
