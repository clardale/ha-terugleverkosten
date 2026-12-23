from datetime import timedelta

from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
import voluptuous as vol

from custom_components.terugleverkosten.const import DATA_URL, DOMEIN

T1, T2, AF = "sensor.terug_1", "sensor.terug_2", "sensor.afname"
KWH = {"unit_of_measurement": "kWh", "device_class": "energy"}


def rij(sleutel, naam, soort, cent):
    return {
        "id": sleutel,
        "leverancier": naam,
        "soort": soort,
        "netto_cent_per_kwh": cent,
        "bron": f"https://{sleutel}.nl/",
        "nagelezen": "22 december 2026",
        "onze_pagina": f"https://zonsom.nl/terugleverkosten-{sleutel}.html",
    }


LIJST = {
    "leveranciers": [
        rij("essent", "Essent", "regel", 0.25),
        rij("vattenfall", "Vattenfall", "geen", ""),
        rij("tibber", "Tibber", "dynamisch", ""),
    ]
}
BASIS = {"leverancier": "essent", "teruglevering": [T1, T2], "stroomprijs": 0.20}


@pytest.fixture
def site(aioclient_mock):
    aioclient_mock.get(DATA_URL, json=LIJST)
    return aioclient_mock


async def start(hass, titel="Essent", **extra):
    entry = MockConfigEntry(domain=DOMEIN, data={**BASIS, **extra}, title=titel)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def waarde(hass, naam):
    return hass.states.get(f"sensor.teruglevering_{naam}").state


async def zet(hass, sensor, stand, eenheid="kWh"):
    hass.states.async_set(sensor, stand, {**KWH, "unit_of_measurement": eenheid})
    await hass.async_block_till_done()


async def test_telt_twee_meters_en_overleeft_een_herstart(hass, site):
    await zet(hass, T1, 1000)
    await zet(hass, T2, 2_000_000, "Wh")
    entry = await start(hass)
    assert waarde(hass, "essent_net_per_kwh") == "0.0025"
    assert waarde(hass, "essent_benefit_of_self_consumption") == "0.1975"
    await zet(hass, T1, 1100)
    await zet(hass, T2, "unavailable")
    await zet(hass, T2, 2_100_000, "Wh")
    assert waarde(hass, "essent_yield_today") == "0.5"
    assert hass.states.get("binary_sensor.teruglevering_essent_exporting_costs_money_now") is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await zet(hass, T1, 1140)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert waarde(hass, "essent_yield_this_year") == "0.6"
    assert hass.states.get("sensor.teruglevering_essent_yield_today").attributes["kwh"] == 240


async def test_site_weg_rekent_door_met_het_laatste_bedrag(hass, aioclient_mock):
    aioclient_mock.get(DATA_URL, status=503)
    await start(hass, laatste_rij=LIJST["leveranciers"][0])
    assert waarde(hass, "essent_net_per_kwh") == "0.0025"


async def test_eigen_bedrag_gaat_voor(hass, site):
    await start(hass, netto_cent=-1.5)
    netto = hass.states.get("sensor.teruglevering_essent_net_per_kwh")
    assert netto.state == "-0.015" and netto.attributes["herkomst"] == "eigen bedrag"


@pytest.mark.parametrize(("prijs", "eenheid"), [(-5, "EUR/MWh"), (-0.5, "ct/kWh")])
async def test_uurprijs_onder_nul_kost_geld(hass, site, prijs, eenheid):
    hass.states.async_set("sensor.uur", 0.10, {"unit_of_measurement": "EUR/kWh"})
    await zet(hass, T1, 10)
    await start(hass, "Tibber", leverancier="tibber", uurprijs="sensor.uur", opslag_cent=2)
    kost = "binary_sensor.teruglevering_tibber_exporting_costs_money_now"
    assert waarde(hass, "tibber_net_per_kwh") == "0.08" and hass.states.get(kost).state == "off"
    await zet(hass, T1, 20)
    hass.states.async_set("sensor.uur", prijs, {"unit_of_measurement": eenheid})
    await hass.async_block_till_done()
    assert waarde(hass, "tibber_net_per_kwh") == "-0.025" and hass.states.get(kost).state == "on"
    await zet(hass, T1, 30)
    assert waarde(hass, "tibber_yield_today") == "0.55"
    # zonder prijs wacht de meter, daarna telt het verschil alsnog mee
    hass.states.async_set("sensor.uur", "unavailable")
    await zet(hass, T1, 40)
    assert waarde(hass, "tibber_yield_today") == "0.55"
    hass.states.async_set("sensor.uur", 0.12, {"unit_of_measurement": "EUR/kWh"})
    await zet(hass, T1, 50)
    assert waarde(hass, "tibber_yield_today") == "2.55"


def statistiek(hass, sensor, totaal, dagen):
    """Elke dag evenveel, tot en met gisteren."""
    eind = dt_util.start_of_local_day()
    async_import_statistics(
        hass,
        {
            "statistic_id": sensor,
            "source": "recorder",
            "name": None,
            "has_sum": True,
            "mean_type": 0,
            "unit_class": "energy",
            "unit_of_measurement": "kWh",
        },
        [
            {
                "start": dt_util.as_utc(
                    dt_util.start_of_local_day(eind.date() - timedelta(days=dagen - i))
                ),
                "state": totaal * (i + 1) / dagen,
                "sum": totaal * (i + 1) / dagen,
            }
            for i in range(dagen)
        ],
    )


@pytest.mark.parametrize(
    ("dagen", "opbrengst", "verlies"), [(365, "6.96", "296.25"), (100, "unknown", "unknown")]
)
async def test_afgelopen_jaar_uit_de_statistieken(
    recorder_mock, hass, site, dagen, opbrengst, verlies
):
    for sensor, totaal in ((T1, 1784.5), (T2, 1000), (AF, 1500)):
        statistiek(hass, sensor, totaal, dagen)
    await async_wait_recording_done(hass)
    await start(hass, afname=[AF])
    jaar = hass.states.get("sensor.teruglevering_essent_past_year_at_2027_rates")
    assert jaar.state == opbrengst and jaar.attributes["dagen_gemeten"] == dagen
    assert waarde(hass, "essent_yearly_loss_without_net_metering") == verlies


async def stap(hass, flow, data):
    return await hass.config_entries.flow.async_configure(flow["flow_id"], data)


async def test_instellen_en_wijzigen(hass, site):
    flow = await hass.config_entries.flow.async_init(DOMEIN, context={"source": "user"})
    # niets vooraf gekozen: anders klikt iemand door met de eerste leverancier van de lijst
    assert isinstance(
        next(k for k in flow["data_schema"].schema if k == "leverancier"), vol.Optional
    )
    fout = await stap(hass, flow, {k: w for k, w in BASIS.items() if k != "leverancier"})
    assert fout["errors"] == {"leverancier": "geen_leverancier"}
    fout = await stap(hass, flow, {**BASIS, "teruglevering": []})
    assert fout["errors"] == {"teruglevering": "geen_meter"}
    fout = await stap(hass, flow, {**BASIS, "afname": [T1]})
    assert fout["errors"] == {"afname": "zelfde_meter"}
    flow = await stap(hass, flow, BASIS)
    assert flow["step_id"] == "bedrag"
    assert flow["description_placeholders"]["bedrag"] == "0,25"
    klaar = await stap(hass, flow, {})
    assert klaar["type"] is FlowResultType.CREATE_ENTRY and klaar["title"] == "Essent"
    await hass.async_block_till_done()
    entry = klaar["result"]
    flow = await hass.config_entries.flow.async_init(
        DOMEIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    flow = await stap(hass, flow, {**BASIS, "leverancier": "vattenfall"})
    klaar = await stap(hass, flow, {"netto_cent": 0.5})
    assert klaar["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.title == "Vattenfall" and entry.data["netto_cent"] == 0.5


async def test_dynamisch_vraagt_een_uurprijs(hass, site):
    flow = await hass.config_entries.flow.async_init(DOMEIN, context={"source": "user"})
    flow = await stap(hass, flow, {**BASIS, "leverancier": "tibber"})
    assert flow["step_id"] == "dynamisch"
    klaar = await stap(hass, flow, {"uurprijs": "sensor.uur", "opslag_cent": 2})
    assert klaar["type"] is FlowResultType.CREATE_ENTRY


async def test_zonder_site_kan_het_met_een_eigen_bedrag(hass, aioclient_mock):
    aioclient_mock.get(DATA_URL, status=503)
    flow = await hass.config_entries.flow.async_init(DOMEIN, context={"source": "user"})
    assert flow["errors"] == {"base": "geen_verbinding"}
    flow = await stap(hass, flow, {**BASIS, "leverancier": "anders"})
    klaar = await stap(hass, flow, {"netto_cent": 1})
    assert klaar["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize("leverancier", ["vattenfall", "anders"])
async def test_zonder_bekend_bedrag_moet_je_er_een_invullen(hass, site, leverancier):
    flow = await hass.config_entries.flow.async_init(DOMEIN, context={"source": "user"})
    flow = await stap(hass, flow, {**BASIS, "leverancier": leverancier})
    # een verplicht getal vult het scherm zelf met het minimum: dat werd stil -50 cent
    (veld,) = flow["data_schema"].schema
    assert isinstance(veld, vol.Optional)
    fout = await stap(hass, flow, {})
    assert fout["step_id"] == "bedrag" and fout["errors"] == {"netto_cent": "geen_bedrag"}
    klaar = await stap(hass, flow, {"netto_cent": 0})
    assert klaar["type"] is FlowResultType.CREATE_ENTRY
    assert klaar["data"]["netto_cent"] == 0
