from datetime import date
import json

import pytest

from custom_components.terugleverkosten.rekenen import (
    Boekhouding,
    Meter,
    verlies_zonder_salderen,
)


def test_meter_telt_alleen_wat_erbij_komt():
    m = Meter()
    assert [m.bij(x) for x in (1000, 1002, 1002, 1005)] == [0, 2, 0, 3]


def test_storing_naar_nul_telt_de_hele_meterstand_niet_mee():
    m = Meter()
    assert [m.bij(x) for x in (1000, 0, 1001)] == [0, 0, 1]


def test_teller_die_elke_dag_opnieuw_begint():
    m = Meter()
    assert [m.bij(x) for x in (12, 0, 1, 3)] == [0, 0, 1, 2]


def test_perioden_beginnen_opnieuw():
    b = Boekhouding()
    b.stand("a", 100, 0.01, date(2026, 12, 31))
    b.stand("a", 110, 0.01, date(2026, 12, 31))
    b.stand("a", 114, 0.02, date(2027, 1, 1))
    assert {k: (p.sinds.isoformat(), p.kwh) for k, p in b.perioden.items()} == {
        "dag": ("2027-01-01", 4),
        "maand": ("2027-01-01", 4),
        "jaar": ("2027-01-01", 4),
    }
    assert b.perioden["dag"].euro == pytest.approx(0.08)
    b.stand("a", 120, 0.02, date(2027, 1, 2))
    assert b.perioden["dag"].kwh == 6 and b.perioden["jaar"].kwh == 10


def test_bewaren_en_teruglezen():
    b = Boekhouding()
    b.stand("a", 100, 0.01, date(2027, 1, 1))
    b.stand("b", 5, 0.01, date(2027, 1, 1))
    b.stand("a", 103, 0.01, date(2027, 1, 1))
    terug = Boekhouding.lees(json.loads(json.dumps(b.bewaar())), ["a"])
    assert list(terug.meters) == ["a"] and terug.perioden == b.perioden
    terug.stand("a", 104, 0.01, date(2027, 1, 1))
    assert terug.perioden["dag"].kwh == 4


def test_verlies_gelijk_aan_de_rekenhulp():
    # 10 panelen, 2.500 kWh verbruik: 2.784,5 kWh terug en 1.500 kWh van het net (zon/model.py)
    assert verlies_zonder_salderen(2784.5, 1500, 0.20, 0.0025) == pytest.approx(296.25)
    # wie minder teruglevert dan afneemt, verliest hooguit wat hij teruglevert
    assert verlies_zonder_salderen(500, 1500, 0.20, 0.0) == pytest.approx(100)
