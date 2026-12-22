"""De gegevens van de leverancier (zonsom.nl), het afgelopen jaar uit de statistieken en de lopende tellers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import math
from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
)
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from .const import (
    ANDERS,
    CONF_AFNAME,
    CONF_LEVERANCIER,
    CONF_NETTO,
    CONF_OPSLAG,
    CONF_PRIJS,
    CONF_RIJ,
    CONF_TERUG,
    CONF_UURPRIJS,
    DATA_URL,
    DOMEIN,
    INTERVAL,
    JAAR_COMPLEET,
    JAAR_DAGEN,
)
from .rekenen import Boekhouding, verlies_zonder_salderen

_LOGGER = logging.getLogger(__name__)
_TIJD = ClientTimeout(total=20)
_BEWAAR_NA = 60  # seconden; een slimme meter meldt zich vaker dan we willen schrijven

type TerugEntry = ConfigEntry[TerugCoordinator]


async def haal_leveranciers(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Alle leveranciers van zonsom.nl, op hun korte naam."""
    async with async_get_clientsession(hass).get(DATA_URL, timeout=_TIJD) as antwoord:
        antwoord.raise_for_status()
        alles = await antwoord.json()
    try:
        return {rij["id"]: rij for rij in alles["leveranciers"]}
    except (KeyError, TypeError) as fout:
        raise ValueError("onverwachte gegevens van zonsom.nl") from fout


def getal(staat: State | None) -> float | None:
    if staat is None or staat.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        waarde = float(staat.state)
    except ValueError:
        return None
    return waarde if math.isfinite(waarde) else None


def in_kwh(staat: State | None) -> float | None:
    waarde = getal(staat)
    if staat is None or waarde is None:
        return None
    eenheid = staat.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
    if eenheid not in EnergyConverter.VALID_UNITS:
        return None
    return EnergyConverter.convert(waarde, eenheid, UnitOfEnergy.KILO_WATT_HOUR)


def in_euro_per_kwh(staat: State | None) -> float | None:
    waarde = getal(staat)
    if staat is None or waarde is None:
        return None
    eenheid = str(staat.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "")).lower()
    if eenheid.endswith("/mwh"):
        waarde /= 1000
    if eenheid.startswith(("ct", "cent", "c/", "¢")):
        waarde /= 100
    return waarde


@dataclass(frozen=True)
class Jaar:
    """Het afgelopen jaar volgens de statistieken van Home Assistant."""

    dagen: int
    terug: float
    afname: float | None

    @property
    def compleet(self) -> bool:
        return self.dagen >= JAAR_COMPLEET


class TerugCoordinator(DataUpdateCoordinator[Jaar | None]):
    config_entry: TerugEntry

    def __init__(self, hass: HomeAssistant, entry: TerugEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=entry.title, update_interval=INTERVAL
        )
        self.keuze = entry.data
        self.rij: dict[str, Any] = entry.data.get(CONF_RIJ) or {}
        self.meters: list[str] = entry.data[CONF_TERUG]
        self.uurprijs: str | None = entry.data.get(CONF_UURPRIJS)
        self.prijs: float = entry.data[CONF_PRIJS]
        self.boek = Boekhouding()
        self._opslag: Store[dict[str, Any]] = Store(hass, 1, f"{DOMEIN}.{entry.entry_id}")

    @property
    def netto(self) -> float | None:
        """Euro per teruggeleverde kWh, na aftrek van de kosten; onder nul betaal je."""
        if self.uurprijs:
            uur = in_euro_per_kwh(self.hass.states.get(self.uurprijs))
            return None if uur is None else uur - self.keuze[CONF_OPSLAG] / 100
        cent = self.keuze.get(CONF_NETTO)
        if cent is None:
            cent = self.rij.get("netto_cent_per_kwh")
        return None if cent in (None, "") else float(cent) / 100

    @property
    def herkomst(self) -> str:
        if self.uurprijs:
            return "uurprijs"
        return "eigen bedrag" if self.keuze.get(CONF_NETTO) is not None else "leverancier"

    @property
    def opbrengst_jaar(self) -> float | None:
        if self.data is None or not self.data.compleet or self.netto is None:
            return None
        return self.data.terug * self.netto

    @property
    def verlies_jaar(self) -> float | None:
        if self.data is None or not self.data.compleet or self.data.afname is None:
            return None
        if self.netto is None:
            return None
        return verlies_zonder_salderen(self.data.terug, self.data.afname, self.prijs, self.netto)

    async def _async_update_data(self) -> Jaar | None:
        if self.keuze[CONF_LEVERANCIER] != ANDERS:
            await self._ververs_leverancier()
        return await self._afgelopen_jaar()

    async def _ververs_leverancier(self) -> None:
        """Lukt het niet, dan rekenen we door met het laatst gelezen bedrag."""
        try:
            nieuw = (await haal_leveranciers(self.hass)).get(self.keuze[CONF_LEVERANCIER])
        except (ClientError, TimeoutError, ValueError) as fout:
            _LOGGER.warning("zonsom.nl niet bereikbaar, we rekenen door: %s", fout)
            return
        if nieuw is None:
            _LOGGER.warning("%s staat niet meer op zonsom.nl", self.keuze[CONF_LEVERANCIER])
        elif nieuw != self.rij:
            self.rij = nieuw
            self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, CONF_RIJ: nieuw}
            )

    async def _afgelopen_jaar(self) -> Jaar | None:
        if "recorder" not in self.hass.config.components:
            return None
        afname: list[str] = self.keuze.get(CONF_AFNAME) or []
        eind = dt_util.start_of_local_day()
        start = dt_util.start_of_local_day(eind.date() - timedelta(days=JAAR_DAGEN))
        try:
            reeksen = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                start,
                eind,
                {*self.meters, *afname},
                "day",
                {"energy": UnitOfEnergy.KILO_WATT_HOUR},
                {"change"},
            )
        except HomeAssistantError as fout:
            _LOGGER.warning("statistieken niet te lezen: %s", fout)
            return None
        if any(not reeksen.get(m) for m in (*self.meters, *afname)):
            return None

        def som(ids: list[str]) -> float:
            return sum(r.get("change") or 0.0 for i in ids for r in reeksen[i])

        eerste = max(reeksen[m][0]["start"] for m in (*self.meters, *afname))
        dagen = round((eind.timestamp() - eerste) / 86400)
        return Jaar(dagen, som(self.meters), som(afname) if afname else None)

    async def begin_met_tellen(self) -> None:
        self.boek = Boekhouding.lees(await self._opslag.async_load(), self.meters)
        self.boek.nieuwe_dag(dt_util.now().date())
        for meter in self.meters:
            self._tel(self.hass.states.get(meter))
        volg = [*self.meters, *([self.uurprijs] if self.uurprijs else [])]
        af = self.config_entry.async_on_unload
        af(async_track_state_change_event(self.hass, volg, self._veranderd))
        af(async_track_time_change(self.hass, self._middernacht, hour=0, minute=0, second=0))

    async def stop(self) -> None:
        await self._opslag.async_save(self.boek.bewaar())

    async def ruim_op(self) -> None:
        await self._opslag.async_remove()

    def _tel(self, staat: State | None) -> None:
        kwh = in_kwh(staat)
        # Zonder prijs blijft de meter staan waar hij stond; zodra er weer een prijs is, telt het verschil mee.
        if staat is None or kwh is None or self.netto is None:
            return
        self.boek.stand(staat.entity_id, kwh, self.netto, dt_util.now().date())
        self._opslag.async_delay_save(self.boek.bewaar, _BEWAAR_NA)

    @callback
    def _veranderd(self, gebeurtenis: Event) -> None:
        if gebeurtenis.data["entity_id"] in self.meters:
            self._tel(gebeurtenis.data["new_state"])
        self.async_update_listeners()

    @callback
    def _middernacht(self, nu: datetime) -> None:
        self.boek.nieuwe_dag(dt_util.now().date())
        self.async_update_listeners()
