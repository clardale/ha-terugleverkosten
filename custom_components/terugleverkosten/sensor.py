"""Sensoren: het netto bedrag per kWh, wat teruglevering opbrengt en wat je mist zonder salderen."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_AFNAME
from .coordinator import TerugCoordinator, TerugEntry
from .entiteit import TerugEntiteit
from .rekenen import PERIODEN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: TerugEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    sensoren: list[SensorEntity] = [Netto(c, "netto"), Voordeel(c, "voordeel")]
    sensoren += [Opbrengst(c, p) for p in PERIODEN]
    # Bij een uurprijs is één bedrag maal een jaar kWh onzin; dan tellen alleen de lopende sensoren.
    if not c.uurprijs:
        sensoren.append(JaarOpbrengst(c, "jaar_opbrengst"))
        if c.keuze.get(CONF_AFNAME):
            sensoren.append(JaarVerlies(c, "jaar_verlies"))
    async_add_entities(sensoren)


class _PerKwh(TerugEntiteit, SensorEntity):
    _attr_native_unit_of_measurement = "EUR/kWh"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 4


class Netto(_PerKwh):
    """De prijs die je in het energiedashboard bij teruglevering kunt kiezen."""

    _attr_icon = "mdi:transmission-tower-export"

    @property
    def native_value(self) -> float | None:
        netto = self.coordinator.netto
        return None if netto is None else round(netto, 6)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        rij = self.coordinator.rij
        return {
            "leverancier": rij.get("leverancier"),
            "herkomst": self.coordinator.herkomst,
            "soort": rij.get("soort"),
            "bron": rij.get("bron"),
            "nagelezen": rij.get("nagelezen"),
        }


class Voordeel(_PerKwh):
    """Hoeveel een kWh meer waard is als je hem zelf gebruikt."""

    _attr_icon = "mdi:home-lightning-bolt"

    @property
    def native_value(self) -> float | None:
        netto = self.coordinator.netto
        return None if netto is None else round(self.coordinator.prijs - netto, 6)


class _Euro(TerugEntiteit, SensorEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_suggested_display_precision = 2


class Opbrengst(_Euro):
    """Loopt mee met de meter en begint elke dag, maand of elk jaar opnieuw."""

    _attr_state_class = SensorStateClass.TOTAL
    _attr_icon = "mdi:solar-power"

    def __init__(self, coordinator: TerugCoordinator, periode: str) -> None:
        super().__init__(coordinator, f"opbrengst_{periode}")
        self.periode = periode

    @property
    def native_value(self) -> float:
        return round(self.coordinator.boek.perioden[self.periode].euro, 4)

    @property
    def last_reset(self) -> datetime:
        return dt_util.start_of_local_day(self.coordinator.boek.perioden[self.periode].sinds)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"kwh": round(self.coordinator.boek.perioden[self.periode].kwh, 3)}


class _Jaar(_Euro):
    """Over de laatste 365 dagen; leeg zolang Home Assistant nog geen jaar aan metingen heeft."""

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        jaar = self.coordinator.data
        if jaar is None:
            return {"dagen_gemeten": 0}
        return {
            "dagen_gemeten": jaar.dagen,
            "teruggeleverd_kwh": round(jaar.terug, 1),
            "afgenomen_kwh": None if jaar.afname is None else round(jaar.afname, 1),
        }


class JaarOpbrengst(_Jaar):
    _attr_icon = "mdi:calendar-check"

    @property
    def native_value(self) -> float | None:
        bedrag = self.coordinator.opbrengst_jaar
        return None if bedrag is None else round(bedrag, 2)


class JaarVerlies(_Jaar):
    _attr_icon = "mdi:cash-minus"

    @property
    def native_value(self) -> float | None:
        bedrag = self.coordinator.verlies_jaar
        return None if bedrag is None else round(bedrag, 2)
