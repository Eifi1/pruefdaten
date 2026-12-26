"""Ein kleiner Dauerlauf mit Störfällen, so wie ihn die Schnittstelle zeigt."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from umgebungstests.hilfen import lade_hoch

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import offene, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

P1 = dauerlaeufe(gesamt=20)[0]
PERSONEN = {
    "kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"}), "k-lea"),
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"}), "k-paul"),
    "kennwort-fach-00000000": Person(
        "Frieda", frozenset({"lesen", "fachverantwortung"}), "k-frieda"
    ),
    "kennwort-verwaltung-00": Person("Vera", frozenset({"lesen", "verwaltung"}), "k-vera"),
}
LEA, PAUL, FRIEDA, VERA = ({"Authorization": f"Bearer {k}"} for k in PERSONEN)


def schluessel(nr: int) -> str:
    return f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"


@dataclass
class Welt:
    api: TestClient
    zugriff: Zugriff
    speicher: S3Speicher  # derselbe, mit dem Zugang der Tests
    dateien: dict[int, int]  # Lastzyklus -> Nummer der Datei
    fremd: int
    inhalt: dict[int, bytes]


def baue_welt(zugriff: Zugriff, speicher: S3Speicher, ordner: Path) -> Welt:
    """Drei Lastzyklen von P1, der erste nachgeliefert, dazu eine fremde Datei in der Quarantäne."""
    dateien: dict[int, int] = {}
    inhalt: dict[int, bytes] = {}
    for nr, variante in ((1, 0), (2, 0), (3, 0), (1, 1)):
        pfad = schreibe_lastzyklus(P1, nr, ordner, zufall(1, P1, nr, variante))
        lade_hoch(speicher, pfad, schluessel(nr))
        nummer = verbuche(zugriff, schluessel(nr)).datei_id
        assert nummer is not None
        dateien[nr], inhalt[nr] = nummer, pfad.read_bytes()
        verarbeite(zugriff, nummer)
    ziel = "rohdaten/P4/2026/03/04/log_0001.tdms"
    lade_hoch(speicher, schreibe_fremd(ordner / "P4", np.random.default_rng(4)), ziel)
    fremd = verbuche(zugriff, ziel).datei_id
    assert fremd is not None
    verarbeite_alle(zugriff, offene(zugriff.sitzungen))
    gib_frei(zugriff.sitzungen, VERSION, "Fachverantwortung")
    api = TestClient(anwendung(zugriff, speicher.bucket, lokal.verfahren(PERSONEN)))
    return Welt(api, zugriff, speicher, dateien, fremd, inhalt)


def hole(welt: Welt, weg: str, **wie: Any) -> Any:
    antwort = welt.api.get(weg, headers=LEA, params=wie)
    assert antwort.status_code == 200, antwort.text
    return antwort.json()
