"""Wat elke sensor deelt: één apparaat per leverancier, met een link naar de uitleg op zonsom.nl."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMEIN, SITE
from .coordinator import TerugCoordinator


class TerugEntiteit(CoordinatorEntity[TerugCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = "Bron: Zonsom (zonsom.nl), CC BY 4.0"

    def __init__(self, coordinator: TerugCoordinator, sleutel: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = sleutel
        self._attr_unique_id = f"{entry.entry_id}_{sleutel}"
        pagina = coordinator.rij.get("onze_pagina", f"{SITE}/")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMEIN, entry.entry_id)},
            name=f"Teruglevering {entry.title}",
            manufacturer="Zonsom",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"{pagina}?van=home-assistant",
        )
