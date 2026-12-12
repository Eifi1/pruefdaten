"""Einstellungen des Übergabedienstes aus einer TOML-Datei. Zugangsdaten kommen aus der Umgebung."""

import os
import tomllib
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path


@dataclass(frozen=True)
class Einstellung:
    pruefstand: str
    ordner: Path  # hier schreibt das Messprogramm
    journal: Path  # merkt sich, was übergeben, quittiert und gelöscht wurde
    endpunkt: str
    bucket: str
    muster: str = "*.tdms"
    # Ausweichweg für Messprogramme ohne vorläufigen Namen: Eine Datei gilt erst als
    # fertig, wenn sie sich so lange nicht geändert hat. Leer heisst: Umbenennen genügt.
    wartefrist: timedelta | None = None
    aufbewahrung: timedelta = timedelta(days=14)  # quittierte Dateien bleiben so lange lokal
    mindestens_frei_byte: int = 0  # darunter weichen die ältesten quittierten Dateien früher
    frist_vorlaeufig: timedelta = timedelta(hours=24)  # danach wird eine .tmp-Datei gemeldet
    pause_s: float = 30.0  # zwischen zwei Durchläufen


def lade(pfad: Path) -> Einstellung:
    with pfad.open("rb") as datei:
        werte = tomllib.load(datei)
    wartefrist = werte.get("wartefrist_s")
    return Einstellung(
        pruefstand=werte["pruefstand"],
        ordner=Path(werte["ordner"]),
        journal=Path(werte["journal"]),
        endpunkt=werte["endpunkt"],
        bucket=werte["bucket"],
        muster=werte.get("muster", "*.tdms"),
        wartefrist=None if wartefrist is None else timedelta(seconds=wartefrist),
        aufbewahrung=timedelta(days=werte.get("aufbewahrung_tage", 14)),
        mindestens_frei_byte=int(werte.get("mindestens_frei_gb", 0) * 1e9),
        frist_vorlaeufig=timedelta(hours=werte.get("frist_vorlaeufig_h", 24)),
        pause_s=float(werte.get("pause_s", 30.0)),
    )


def zugang() -> tuple[str, str]:
    """Zugang und Geheimnis für den Speicher. Sie stehen nie in der TOML-Datei."""
    return os.environ["SPEICHER_ZUGANG"], os.environ["SPEICHER_GEHEIMNIS"]
