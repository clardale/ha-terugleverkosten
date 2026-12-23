"""Instellen: leverancier en meters, en alleen als het nodig is een eigen bedrag of een uurprijs."""

from __future__ import annotations

from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
import voluptuous as vol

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
    DOMEIN,
    DYNAMISCH,
    OPSLAG_STANDAARD,
    PRIJS_STANDAARD,
)
from .coordinator import haal_leveranciers

METERS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy", multiple=True)
)


def _getal(laag: float, hoog: float, stap: str, eenheid: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=laag, max=hoog, step=stap, unit_of_measurement=eenheid, mode="box"
        )
    )


def _keuzetekst(rij: dict[str, Any]) -> str:
    cent = rij.get("netto_cent_per_kwh")
    if cent not in (None, ""):
        return f"{rij['leverancier']} ({float(cent):.2f} ct/kWh)".replace(".", ",")
    return f"{rij['leverancier']} (dynamisch)" if rij["soort"] == DYNAMISCH else rij["leverancier"]


class TerugConfigFlow(ConfigFlow, domain=DOMEIN):
    VERSION = 1

    def __init__(self) -> None:
        self._rijen: dict[str, dict[str, Any]] = {}
        self._keuze: dict[str, Any] = {}

    @property
    def _oud(self) -> dict[str, Any]:
        if self.source == SOURCE_RECONFIGURE:
            return dict(self._get_reconfigure_entry().data)
        return {CONF_PRIJS: PRIJS_STANDAARD, CONF_OPSLAG: OPSLAG_STANDAARD}

    async def async_step_reconfigure(self, user_input: dict | None = None) -> ConfigFlowResult:
        return await self.async_step_user(user_input)

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        fouten: dict[str, str] = {}
        if not self._rijen:
            try:
                self._rijen = await haal_leveranciers(self.hass)
            except ClientError, TimeoutError, ValueError:
                # Zonder de lijst kan het nog wel met een eigen bedrag.
                fouten["base"] = "geen_verbinding"
        if user_input is not None:
            if not user_input.get(CONF_LEVERANCIER):
                fouten[CONF_LEVERANCIER] = "geen_leverancier"
            elif not user_input[CONF_TERUG]:
                fouten[CONF_TERUG] = "geen_meter"
            elif set(user_input[CONF_TERUG]) & set(user_input.get(CONF_AFNAME, [])):
                fouten[CONF_AFNAME] = "zelfde_meter"
            elif user_input[CONF_LEVERANCIER] in (*self._rijen, ANDERS):
                self._keuze = user_input
                rij = self._rijen.get(user_input[CONF_LEVERANCIER], {})
                if rij.get("soort") == DYNAMISCH:
                    return await self.async_step_dynamisch()
                return await self.async_step_bedrag()
        opties = [
            selector.SelectOptionDict(value=k, label=_keuzetekst(r)) for k, r in self._rijen.items()
        ]
        opties.append(selector.SelectOptionDict(value=ANDERS, label="Andere leverancier"))
        schema = vol.Schema(
            {
                # Optional: een verplichte keuzelijst zet Home Assistant zelf op de eerste leverancier.
                vol.Optional(CONF_LEVERANCIER): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=opties, mode=selector.SelectSelectorMode.DROPDOWN
                    )
                ),
                vol.Required(CONF_TERUG): METERS,
                vol.Optional(CONF_AFNAME): METERS,
                vol.Required(CONF_PRIJS): _getal(0, 2, "any", "€/kWh"),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or self._oud),
            errors=fouten,
        )

    async def async_step_bedrag(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Een eigen bedrag: verplicht als de leverancier er geen noemt, anders mag het leeg blijven.

        Het veld is altijd Optional: een verplicht getal vult Home Assistant zelf met het minimum, dus -50 cent.
        """
        rij = self._rijen.get(self._keuze[CONF_LEVERANCIER], {})
        cent = rij.get("netto_cent_per_kwh")
        bekend = cent not in (None, "")
        fouten: dict[str, str] = {}
        if user_input is not None:
            if bekend or user_input.get(CONF_NETTO) is not None:
                return await self._klaar(user_input)
            fouten[CONF_NETTO] = "geen_bedrag"
        zelfde = self._oud.get(CONF_LEVERANCIER) == self._keuze[CONF_LEVERANCIER]
        return self.async_show_form(
            step_id="bedrag",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_NETTO): _getal(-50, 50, "any", "ct/kWh")}),
                self._oud if zelfde else {},
            ),
            errors=fouten,
            description_placeholders={
                "leverancier": rij.get("leverancier", "Andere leverancier"),
                "bedrag": f"{float(cent):.2f}".replace(".", ",") if bekend else "–",
                "bron": rij.get("bron", "https://zonsom.nl/terugleverkosten-per-leverancier.html"),
            },
        )

    async def async_step_dynamisch(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._klaar(user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_UURPRIJS): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["sensor", "input_number"])
                ),
                vol.Required(CONF_OPSLAG): _getal(-10, 20, "any", "ct/kWh"),
            }
        )
        return self.async_show_form(
            step_id="dynamisch",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_OPSLAG: OPSLAG_STANDAARD, **self._oud}
            ),
        )

    async def _klaar(self, rest: dict[str, Any]) -> ConfigFlowResult:
        leverancier = self._keuze[CONF_LEVERANCIER]
        rij = self._rijen.get(leverancier, {})
        data = {**self._keuze, **rest, CONF_RIJ: rij}
        titel = rij.get("leverancier", "eigen bedrag")
        uniek = "_".join([leverancier, *sorted(data[CONF_TERUG])])
        await self.async_set_unique_id(uniek)
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            if uniek != entry.unique_id:
                self._abort_if_unique_id_configured()
            return self.async_update_reload_and_abort(
                entry, unique_id=uniek, title=titel, data=data
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=titel, data=data)
