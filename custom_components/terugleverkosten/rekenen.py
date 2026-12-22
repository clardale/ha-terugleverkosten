"""Het rekenwerk, zonder Home Assistant: meterstanden, bedragen per periode en het jaar na het salderen."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Final

PERIODEN: Final = ("dag", "maand", "jaar")


def begin(periode: str, dag: date) -> date:
    """De eerste dag van de dag, de maand of het jaar waar deze dag in valt."""
    if periode == "jaar":
        return dag.replace(month=1, day=1)
    return dag.replace(day=1) if periode == "maand" else dag


def verlies_zonder_salderen(terug: float, afname: float, prijs: float, netto: float) -> float:
    """Wat je per jaar misloopt: salderen gold voor hooguit zoveel kWh als je ook van het net haalt."""
    return min(terug, afname) * (prijs - netto)


@dataclass
class Meter:
    """Een meterstand die alleen oploopt, op een nieuwe dag of na een storing terug kan vallen."""

    laatste: float | None = None
    voor_daling: float | None = None

    def bij(self, stand: float) -> float:
        """Hoeveel kWh erbij kwam sinds de vorige stand."""
        if self.laatste is None:
            self.laatste = stand
            return 0.0
        if stand < self.laatste:
            # Een teller die opnieuw begint, of een sensor die even nul meldt. Dat blijkt pas bij de volgende stand.
            if self.voor_daling is None:
                self.voor_daling = self.laatste
            self.laatste = stand
            return 0.0
        if stand == self.laatste:
            return 0.0
        vanaf = self.laatste
        if self.voor_daling is not None and stand >= self.voor_daling:
            vanaf = self.voor_daling
        self.voor_daling = None
        self.laatste = stand
        return stand - vanaf


@dataclass
class Periode:
    sinds: date
    kwh: float = 0.0
    euro: float = 0.0


@dataclass
class Boekhouding:
    """Teruggeleverde kWh en euro's per dag, maand en jaar; elke kWh tegen de prijs van dat moment."""

    meters: dict[str, Meter] = field(default_factory=dict)
    perioden: dict[str, Periode] = field(default_factory=dict)

    def nieuwe_dag(self, vandaag: date) -> None:
        for naam in PERIODEN:
            sinds = begin(naam, vandaag)
            if naam not in self.perioden or self.perioden[naam].sinds != sinds:
                self.perioden[naam] = Periode(sinds)

    def stand(self, meter: str, kwh: float, netto: float, vandaag: date) -> None:
        self.nieuwe_dag(vandaag)
        erbij = self.meters.setdefault(meter, Meter()).bij(kwh)
        for p in self.perioden.values():
            p.kwh += erbij
            p.euro += erbij * netto

    def bewaar(self) -> dict[str, Any]:
        return {
            "meters": {k: [m.laatste, m.voor_daling] for k, m in self.meters.items()},
            "perioden": {k: [p.sinds.isoformat(), p.kwh, p.euro] for k, p in self.perioden.items()},
        }

    @classmethod
    def lees(cls, bewaard: dict[str, Any] | None, meters: list[str]) -> Boekhouding:
        """De bewaarde stand; meters die niet meer gekozen zijn, vallen af."""
        if not bewaard:
            return cls()
        return cls(
            {k: Meter(*v) for k, v in bewaard["meters"].items() if k in meters},
            {
                k: Periode(date.fromisoformat(s), kwh, euro)
                for k, (s, kwh, euro) in bewaard["perioden"].items()
            },
        )
