"""Vaste waarden voor Terugleverkosten 2027."""

from datetime import timedelta
from typing import Final

DOMEIN: Final = "terugleverkosten"
SITE: Final = "https://zonsom.nl"
DATA_URL: Final = SITE + "/data/leveranciers.json"

CONF_LEVERANCIER: Final = "leverancier"
CONF_TERUG: Final = "teruglevering"  # energiesensoren, kWh naar het net
CONF_AFNAME: Final = "afname"  # energiesensoren, kWh van het net
CONF_PRIJS: Final = "stroomprijs"  # euro per kWh die je inkoopt
CONF_NETTO: Final = "netto_cent"  # eigen bedrag uit het contract, cent per kWh
CONF_UURPRIJS: Final = "uurprijs"  # sensor met de prijs van dit uur
CONF_OPSLAG: Final = "opslag_cent"  # wat de leverancier van de uurprijs aftrekt
CONF_RIJ: Final = "laatste_rij"  # de laatst gelezen gegevens, voor als de site even weg is

ANDERS: Final = "anders"
DYNAMISCH: Final = "dynamisch"

PRIJS_STANDAARD: Final = 0.20  # gelijk aan de rekenhulp op zonsom.nl
OPSLAG_STANDAARD: Final = 2.0  # idem, een schatting

INTERVAL: Final = timedelta(hours=12)
JAAR_DAGEN: Final = 365
JAAR_COMPLEET: Final = 360  # vanaf zoveel dagen meetgegevens noemen we het een jaar
