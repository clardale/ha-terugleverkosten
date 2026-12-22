"""Bij een dynamisch contract: kost terugleveren nu geld?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TerugEntry
from .entiteit import TerugEntiteit

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: TerugEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.uurprijs:
        async_add_entities([KostGeld(entry.runtime_data, "kost_geld")])


class KostGeld(TerugEntiteit, BinarySensorEntity):
    _attr_icon = "mdi:transmission-tower-import"

    @property
    def is_on(self) -> bool | None:
        netto = self.coordinator.netto
        return None if netto is None else netto < 0
