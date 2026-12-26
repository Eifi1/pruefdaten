"""Was Postgres zu den Dauerläufen zählt, verglichen mit denselben Regeln in Python."""

from itertools import product
from pathlib import Path

import pytest
from sqlalchemy import select, update
from umgebungstests.hilfen import Hochladen

from pruefdaten_datenbank.modelle import DimMessdatei, FaktRegelguete, Versuch
from pruefdaten_plattform.betrieb.laufzahlen import HOECHSTENS, ergaenze, laufzahlen
from pruefdaten_plattform.betrieb.profillauf import Grenze
from pruefdaten_plattform.grenzen import pruefe
from pruefdaten_plattform.verarbeiten import verarbeite
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

P1 = dauerlaeufe(gesamt=20)[0]


@pytest.fixture
def dateien(zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path) -> list[int]:
    ids = []
    for nr in (1, 2, 3):
        ziel = f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr)), ziel)
        datei_id = verbuche(zugriff, ziel).datei_id
        assert datei_id is not None
        verarbeite(zugriff, datei_id)
        ids.append(datei_id)
    return ids


def test_zahlen_eines_dauerlaufs(zugriff: Zugriff, dateien: list[int]) -> None:
    with zugriff.sitzungen() as sitzung:
        (lauf,) = laufzahlen(sitzung)
        (ganz,) = ergaenze(sitzung, [lauf], {lauf.versuch_id: {}})
        assert ergaenze(sitzung, [], {}) == []

    assert (lauf.versuch, lauf.pruefstand, lauf.lastzyklen, lauf.letzter_lastzyklus) == (
        "P1-V001",
        "P1",
        3,
        3,
    )
    assert lauf.takt_s == P1.dauer_s + P1.pause_s
    assert ganz.regelkreise == {"kraft"}
    assert ganz.uebliche_groesse is not None
    assert (ganz.verletzungen, ganz.juengste_verletzungen) == (0, ())


def test_die_datenbank_prueft_grenzen_wie_die_regel_selbst(
    zugriff: Zugriff, dateien: list[int]
) -> None:
    with zugriff.sitzungen.begin() as sitzung:
        for datei_id, r2 in zip(dateien, (0.99, None, 0.97), strict=True):
            sitzung.execute(
                update(FaktRegelguete)
                .where(
                    FaktRegelguete.messdatei_key.in_(
                        select(DimMessdatei.messdatei_key).where(DimMessdatei.buch_id == datei_id)
                    )
                )
                .values(r2=r2)
            )
    with zugriff.sitzungen() as sitzung:
        (lauf,) = laufzahlen(sitzung)
        # Mit einer unmöglich engen Grenze kommen alle Werte an, auch ohne R²
        eng = Grenze(regelkreis="kraft", r2_mindestens=2, abweichung_hoechstens=-1)
        (alle,) = ergaenze(sitzung, [lauf], {lauf.versuch_id: {"kraft": eng}})
        assert [v.datei_id for v in alle.juengste_verletzungen] == dateien[::-1]

        for r2, abweichung in product((0.96, 0.97, 0.98, 0.995), (0.0, 0.02, 0.5)):
            g = Grenze(regelkreis="kraft", r2_mindestens=r2, abweichung_hoechstens=abweichung)
            grenzen = {"kraft": g}
            (gezaehlt,) = ergaenze(sitzung, [lauf], {lauf.versuch_id: grenzen})
            assert gezaehlt.juengste_verletzungen == tuple(
                v
                for v in alle.juengste_verletzungen
                if pruefe(v.regelkreis, v.r2, v.abweichung_anteil, grenzen)
            )
            assert gezaehlt.verletzungen == len(gezaehlt.juengste_verletzungen) <= HOECHSTENS


def test_ein_versuch_ohne_dateien_ist_kein_dauerlauf(zugriff: Zugriff, dateien: list[int]) -> None:
    with zugriff.sitzungen.begin() as sitzung:
        pruefstand = sitzung.scalars(select(Versuch.pruefstand_id)).one()
        sitzung.add(Versuch(name="P1-V002", pruefstand_id=pruefstand))
    with zugriff.sitzungen() as sitzung:
        assert [lauf.versuch for lauf in laufzahlen(sitzung)] == ["P1-V001"]
