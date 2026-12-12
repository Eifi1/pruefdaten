"""Freigabe einer neuen Version der Rechenvorschrift und Neuberechnung."""

from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from umgebungstests.hilfen import Hochladen, Sitzungen

from pruefdaten_datenbank.modelle import FaktKennwertDatei
from pruefdaten_plattform.freigabe import gib_frei, versionen
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import veraltete, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

P1 = dauerlaeufe(gesamt=20)[0]
ALT, NEU = "1.0.0", "1.1.0"


def sichtbar(sitzungen: Sitzungen) -> dict[int, str]:
    """Je Lastzyklus die Version, deren Kennwerte das Labor sieht."""
    with sitzungen() as sitzung:
        zeilen = sitzung.execute(
            text("SELECT DISTINCT lastzyklus, version FROM kennwerte.sicht_kennwerte")
        ).all()
    return {zeile.lastzyklus: zeile.version for zeile in zeilen}


def test_neue_version_gilt_erst_nach_der_freigabe(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    def liefere(nr: int) -> Any:
        ziel = f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr)), ziel)
        return verbuche(sitzungen, speicher, ziel).datei_id

    # Stand vor der Änderung: zwei Dateien, gerechnet mit der freigegebenen Version
    erste, zweite = liefere(1), liefere(2)
    verarbeite_alle(sitzungen, speicher, [erste, zweite], version=ALT)
    assert gib_frei(sitzungen, ALT, "Fachverantwortung")
    assert sichtbar(sitzungen) == {1: ALT, 2: ALT}

    # Eine neue Version der Fachlogik ist installiert. Eine Datei, die jetzt eingeht, wird
    # damit gerechnet. Das Labor sieht ihre Kennwerte noch nicht.
    dritte = liefere(3)
    assert verarbeite(sitzungen, speicher, dritte, version=NEU) == "geprueft"
    assert sichtbar(sitzungen) == {1: ALT, 2: ALT}
    assert [(v.version, v.freigegeben_am is not None) for v in versionen(sitzungen)] == [
        (ALT, True),
        (NEU, False),
    ]

    # Freigabe: Die neue Datei erscheint, die alten zeigen noch die Werte der alten Version
    assert gib_frei(sitzungen, NEU, "Fachverantwortung", bemerkung="Hysterese angepasst")
    assert not gib_frei(sitzungen, NEU, "jemand anderes")  # zweimal freigeben ändert nichts
    assert sichtbar(sitzungen) == {1: ALT, 2: ALT, 3: NEU}

    # Neuberechnung: Betroffen sind die Dateien ohne Kennwerte der neuen Version
    assert veraltete(sitzungen, NEU) == [erste, zweite]
    lauf = verarbeite_alle(sitzungen, speicher, veraltete(sitzungen, NEU), version=NEU)
    assert lauf.geprueft == [erste, zweite]
    assert veraltete(sitzungen, NEU) == []
    assert sichtbar(sitzungen) == {1: NEU, 2: NEU, 3: NEU}

    # Die Kennwerte der alten Version sind nicht überschrieben, sie stehen daneben
    with sitzungen() as sitzung:
        je_version = sorted(sitzung.scalars(select(FaktKennwertDatei.version)))
    assert je_version == [ALT, ALT, NEU, NEU, NEU]
    assert versionen(sitzungen)[1].freigegeben_von == "Fachverantwortung"
