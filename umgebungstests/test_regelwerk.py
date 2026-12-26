"""Die Regeln in der Datenbank: Grundstock, wie sie gelten, und was jede Untersuchung festhält."""

from sqlalchemy import select

from pruefdaten_datenbank.modelle import Regel
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.regeln import GRUNDSTOCK
from pruefdaten_plattform.regelwerk import als_inhalt, lade_regelwerk


def test_fassung_1_ist_der_grundstock_aus_dem_code(sitzungen: Sitzungen) -> None:
    """Die Migration hat die Regeln als Text übernommen. Weichen sie vom Code ab, hat jemand
    den Grundstock geändert, ohne dass die Datenbank es erfährt."""
    with sitzungen() as sitzung:
        erste = {
            r.messprogramm: r.inhalt
            for r in sitzung.scalars(
                select(Regel).where(Regel.fassung == 1, Regel.pruefstand.is_(None))
            )
        }

    assert erste == {p.name: als_inhalt(p) for p in GRUNDSTOCK}


def test_es_gilt_je_programm_genau_eine_regel(sitzungen: Sitzungen) -> None:
    with sitzungen() as sitzung:
        werk = lade_regelwerk(sitzung)

    namen = [p.name for p in werk.programme]
    assert len(namen) == len(set(namen))
    assert set(namen) >= {p.name for p in GRUNDSTOCK}
    assert all(werk.herkunft(name, "P1")[0] is not None for name in namen)
