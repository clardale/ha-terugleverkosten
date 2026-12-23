# Terugleverkosten 2027 voor Home Assistant

Op 1 januari 2027 stopt het salderen. Deze integratie rekent met je eigen meterstanden uit wat je teruggeleverde stroom
daarna waard is bij jouw leverancier. Gratis, **zonder account bij ons en zonder sleutel**. De bedragen komen van
[zonsom.nl](https://zonsom.nl/home-assistant.html), dat bijhoudt wat 15 energieleveranciers zelf schrijven.
*([English below](#english))*

![Een dashboard met het netto bedrag per kWh bij Essent, een uurprijs onder nul en hetzelfde jaar bij drie leveranciers](docs/dashboard.png)

*Voorbeeld met 2.784,5 kWh teruglevering en 1.500 kWh afname per jaar. De bedragen van Eneco en ENGIE zijn hun eigen
rekenvoorbeelden, geen toezegging.*

## Installeren

[![Open je Home Assistant en voeg deze repository toe aan de Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=clardale&repository=ha-terugleverkosten&category=integration)

1. Druk op de knop hierboven. Of ga naar *Instellingen*, *Marketplace*, *Via link toevoegen* en plak
   `https://github.com/clardale/ha-terugleverkosten`. Druk op *Toevoegen*. De eerste keer vraagt Home
   Assistant je akkoord op de risico's, en om GitHub te koppelen; daar heb je een gratis GitHub-account voor nodig. Druk na het koppelen nog een keer op de knop.
2. Kies *Installeren*. Vraagt Home Assistant daarna om een herstart, doe die dan eerst.
3. *Instellingen*, *Apparaten en diensten*, *Integratie toevoegen*, *Terugleverkosten 2027*.
4. Kies je leverancier en de meters voor teruglevering, bij een slimme meter meestal tarief 1 en tarief 2.

Je kunt meer leveranciers toevoegen met dezelfde meters en ze naast elkaar zetten.

De Marketplace zit in Home Assistant sinds versie 2026.11. Op een oudere versie gaat het via [HACS](https://hacs.xyz), met
dezelfde knop. Met de hand kan ook: kopieer `custom_components/terugleverkosten` naar de map `custom_components`
in je configuratiemap en start Home Assistant opnieuw.

## Welk bedrag gebruikt hij?

| Je leverancier | Wat er gebeurt |
|---|---|
| noemt een bedrag (nu Eneco, Energiedirect, ENGIE en Essent) | dat bedrag, elke twaalf uur nagekeken; een eigen bedrag uit je contract gaat voor |
| noemt nog geen bedrag, of staat er niet bij | je vult het in: terugleververgoeding min terugleverkosten |
| dynamisch (nu ANWB Energie, Frank Energie, Tibber en Zonneplan) | je kiest een sensor met de uurprijs, en wat de leverancier daarvan aftrekt |

## Sensoren

- **Netto per kWh**: terugleververgoeding min terugleverkosten. Onder nul betaal je.
- **Voordeel van zelf gebruiken**: hoeveel een kWh meer waard is als je hem niet teruglevert.
- **Opbrengst vandaag, deze maand, dit jaar**: loopt mee met je meter, elke kWh tegen de prijs van dat moment. Telt
  vanaf het moment dat je de integratie toevoegt.
- **Afgelopen jaar tegen 2027**: je teruglevering van de laatste 365 dagen, uit de statistieken die Home Assistant al
  bewaart, tegen het bedrag van je leverancier. Leeg zolang er minder dan 360 dagen gemeten zijn. Niet bij een uurprijs.
- **Per jaar kwijt zonder salderen**: hetzelfde jaar, vergeleken met salderen. Hiervoor kies je ook je meters voor
  afname. Niet bij een uurprijs.
- **Terugleveren kost nu geld** (aan of uit): alleen bij een uurprijs.

Tot en met 31 december 2026 geldt het salderen nog. Tot die dag laten de bedragen zien wat het in 2027 zou zijn.
Vaste terugleverkosten per maand rekent de integratie niet mee.

## In het energiedashboard

*Instellingen*, *Dashboards*, *Energie*, *Netaansluiting toevoegen*: kies je meter bij *Naar het net geëxporteerde
energie*, daarna *Gebruik een entiteit met de huidige prijs*
en dan **Netto per kWh**.

## De boiler aan als terugleveren geld kost

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.teruglevering_tibber_terugleveren_kost_nu_geld
    to: "on"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.boiler
```

De namen van de sensoren volgen de taal van je Home Assistant.

## Privacy

Home Assistant haalt bij zonsom.nl alleen de lijst met leveranciers op. Je meterstanden en je keuze verlaten je huis niet.

## English

Dutch net metering (*salderen*) ends on 1 January 2027. This integration uses your own meter readings to work out what
exported electricity is worth afterwards with your Dutch supplier. It provides the net amount per kWh (usable in the
Energy dashboard), the yield per day, month and year, the past 365 days at 2027 rates, the yearly loss without net
metering, and for dynamic contracts a binary sensor that turns on when exporting costs money. Use the button above, or go to
*Settings*, *Marketplace*, *Add from link* and paste the address of this repository (Home Assistant 2026.11 or newer asks you to
connect GitHub first; older versions use HACS). No key needed. The interface is available in Dutch and English.

## Bronnen

De bedragen: [Zonsom](https://zonsom.nl/open-data.html), CC BY 4.0, met per leverancier de pagina waar het staat en de dag
waarop die gelezen is. Geen van de leveranciers heeft deze integratie goedgekeurd of aanbevolen. Je contract gaat altijd voor.

## Ontwikkelen

```bash
uv venv --python 3.14 && uv pip install pytest-homeassistant-custom-component ruff
grep -v '^#' .venv/lib/python3.14/site-packages/homeassistant/package_constraints.txt > /tmp/c.txt
uv pip install -c /tmp/c.txt habluetooth
.venv/bin/python -m pytest -q
```

Onderhouden door [Clardale](https://clardale.com), het bedrijf achter zonsom.nl. Fout of idee:
[issues](https://github.com/clardale/ha-terugleverkosten/issues). Licentie: MIT.
