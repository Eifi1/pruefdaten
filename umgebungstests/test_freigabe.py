"""Freigabe einer neuen Version der Rechenvorschrift und Neuberechnung."""

from dataclasses import asdict
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, text
from umgebungstests.hilfen import Hochladen

from pruefdaten_datenbank.modelle import (
    DimKanal,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    Rechenvorschrift,
)
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.rechnungen import rechnungen
from pruefdaten_plattform.freigabe import gib_frei, versionen
from pruefdaten_plattform.nachrechnen import (
    mit_ausstehenden,
    nachzurechnen,
    veraltete,
)
from pruefdaten_plattform.verarbeiten import verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle.abfragen import rechenvorschriften as abfragen
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

P1, _, _, P5 = dauerlaeufe(gesamt=20)
ALT, NEU = "0.8.0", "0.9.0"  # ihre Rechnungen sind nicht festgehalten


def sichtbar(sitzungen: Sitzungen) -> dict[int, str]:
    """Je Lastzyklus die Version, deren Kennwerte das Labor sieht."""
    with sitzungen() as sitzung:
        zeilen = sitzung.execute(
            text("SELECT DISTINCT lastzyklus, version FROM kennwerte.sicht_kennwerte")
        ).all()
    return {zeile.lastzyklus: zeile.version for zeile in zeilen}


def test_neue_version_gilt_erst_nach_der_freigabe(
    zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    def liefere(nr: int) -> Any:
        ziel = f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr)), ziel)
        return verbuche(zugriff, ziel).datei_id

    # Stand vor der Änderung: zwei Dateien, gerechnet mit der freigegebenen Version
    erste, zweite = liefere(1), liefere(2)
    verarbeite_alle(zugriff, [erste, zweite], version=ALT)
    assert gib_frei(zugriff.sitzungen, ALT, "Fachverantwortung")
    assert sichtbar(zugriff.sitzungen) == {1: ALT, 2: ALT}

    # Eine neue Version der Fachlogik ist installiert. Eine Datei, die jetzt eingeht, wird
    # damit gerechnet. Das Labor sieht ihre Kennwerte noch nicht.
    dritte = liefere(3)
    assert verarbeite(zugriff, dritte, version=NEU) == "geprueft"
    assert sichtbar(zugriff.sitzungen) == {1: ALT, 2: ALT}
    # Schon gerechnet heisst nicht mehr nachzurechnen, betroffen ist sie trotzdem
    with zugriff.sitzungen() as sitzung:
        assert nachzurechnen(sitzung, NEU) == [erste, zweite]
        assert nachzurechnen(sitzung, NEU, auch_gerechnete=True) == [erste, zweite, dritte]
    assert [(v.version, v.freigegeben_am is not None) for v in versionen(zugriff.sitzungen)] == [
        (ALT, True),
        (NEU, False),
    ]

    # Freigabe: Die neue Datei erscheint, die alten zeigen noch die Werte der alten Version
    assert gib_frei(zugriff.sitzungen, NEU, "Fachverantwortung", bemerkung="Hysterese angepasst")
    assert not gib_frei(zugriff.sitzungen, NEU, "jemand anderes")  # zweimal freigeben ändert nichts
    assert sichtbar(zugriff.sitzungen) == {1: ALT, 2: ALT, 3: NEU}

    # Neuberechnung: Betroffen sind die Dateien ohne Kennwerte der neuen Version
    assert veraltete(zugriff.sitzungen, NEU) == [erste, zweite]
    lauf = verarbeite_alle(zugriff, veraltete(zugriff.sitzungen, NEU), version=NEU)
    assert lauf.geprueft == [erste, zweite]
    assert veraltete(zugriff.sitzungen, NEU) == []
    assert sichtbar(zugriff.sitzungen) == {1: NEU, 2: NEU, 3: NEU}

    # Die Kennwerte der alten Version sind nicht überschrieben, sie stehen daneben
    with zugriff.sitzungen() as sitzung:
        je_version = sorted(sitzung.scalars(select(FaktKennwertDatei.version)))
    assert je_version == [ALT, ALT, NEU, NEU, NEU]
    assert versionen(zugriff.sitzungen)[1].freigegeben_von == "Fachverantwortung"


def test_nachgerechnet_werden_nur_die_betroffenen_dateien(
    zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    """Die alte Version kannte die Regelgüte des Drucks nicht. Nur P5 misst Druck."""
    dateien: dict[str, int] = {}
    for d in (P1, P5):
        ziel = f"rohdaten/{d.pruefstand}/2026/03/04/{d.versuch}_0001.tdms"
        lade_hoch(schreibe_lastzyklus(d, 1, tmp_path, zufall(1, d, 1)), ziel)
        datei_id = verbuche(zugriff, ziel).datei_id
        assert datei_id is not None
        dateien[d.pruefstand] = datei_id
    verarbeite_alle(zugriff, list(dateien.values()), version=ALT)
    gib_frei(zugriff.sitzungen, ALT, "Fachverantwortung")
    with zugriff.sitzungen.begin() as sitzung:
        sitzung.get_one(Rechenvorschrift, ALT).rechnungen = [
            asdict(r) for r in rechnungen() if r.name != "regelguete/druck"
        ]

    assert veraltete(zugriff.sitzungen) == [dateien["P5"]]
    # Dasselbe zum Durchspielen: Druck gibt es nur an P5, Minimum und Maximum an beiden
    with zugriff.sitzungen() as sitzung:
        folgen = {f.name: f for f in abfragen.folgen(sitzung)}
        stand = abfragen.rechenvorschriften(sitzung)
    druck = folgen["regelguete/druck"]
    assert (druck.dateien, druck.beispiel) == (1, dateien["P5"])
    assert [v.name for v in druck.versuche] == [P5.versuch]
    assert folgen["grundkennwerte"].dateien == 2
    # Der Verlauf je Version nennt dieselbe Änderung wie die Karte vor der Freigabe
    neu, alt = stand.versionen
    assert (stand.betroffen, neu.vorige, alt.aenderungen) == (1, ALT, None)
    assert neu.aenderungen == stand.aenderungen
    assert [(a.bezeichnung, a.art) for a in neu.aenderungen or []] == [("Regelgüte Druck", "neu")]
    gib_frei(zugriff.sitzungen, VERSION, "Fachverantwortung")
    with zugriff.sitzungen() as sitzung:
        warten = mit_ausstehenden(sitzung, {1: [dateien["P1"]], 2: [dateien["P5"]]})
    assert warten == {2}

    verarbeite_alle(zugriff, veraltete(zugriff.sitzungen))

    assert veraltete(zugriff.sitzungen) == []
    with zugriff.sitzungen() as sitzung:
        zeilen = sitzung.execute(
            text("SELECT pruefstand, version FROM kennwerte.sicht_messdatei ORDER BY pruefstand")
        ).all()
        assert mit_ausstehenden(sitzung, {1: [dateien["P1"]], 2: [dateien["P5"]]}) == set()
    assert [tuple(z) for z in zeilen] == [("P1", ALT), ("P5", VERSION)]


def test_ein_signal_das_erst_die_neue_version_kennt_wird_nachgerechnet(
    zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    """Die alte Version hat zu ihm nichts gerechnet. Dass es da ist, zeigt nur der Aufbau."""
    ziel = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"
    lade_hoch(schreibe_lastzyklus(P1, 1, tmp_path, zufall(1, P1, 1)), ziel)
    datei_id = verbuche(zugriff, ziel).datei_id
    assert datei_id is not None
    verarbeite(zugriff, datei_id, version=ALT)
    gib_frei(zugriff.sitzungen, ALT, "Fachverantwortung")
    with zugriff.sitzungen.begin() as sitzung:
        # Beide Versionen rechnen dasselbe, nur kannte die alte die Temperatur nicht
        sitzung.get_one(Rechenvorschrift, ALT).rechnungen = [asdict(r) for r in rechnungen()]
    assert veraltete(zugriff.sitzungen) == []

    with zugriff.sitzungen.begin() as sitzung:
        temperatur = select(DimKanal.kanal_key).where(DimKanal.signal == "temperatur")
        for tabelle in (FaktKennwertZusatz, FaktKollektiv, FaktKennwertKanal):
            sitzung.execute(delete(tabelle).where(tabelle.kanal_key.in_(temperatur)))

    assert veraltete(zugriff.sitzungen) == [datei_id]
    with zugriff.sitzungen() as sitzung:
        assert nachzurechnen(sitzung, nur=[datei_id + 1]) == []
