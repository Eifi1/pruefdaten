"""Untersucht eine Messdatei, ohne die Datenbank zu kennen.

Ergebnis ist entweder alles, was in die Datenbank und in den Speicher soll, oder der Grund
für die Quarantäne. Dazwischen gibt es nichts: Eine Datei, die sich nur halb auswerten
lässt, geht in die Quarantäne.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pruefdaten_fachlogik.auswertung import Ergebnis, auswerten
from pruefdaten_plattform import PRUEFSTAND_UNBEKANNT, regeln
from pruefdaten_plattform.lesen import NichtLesbar, als_zeitpunkt, lies_messung, lies_struktur
from pruefdaten_plattform.regeln import Wert
from pruefdaten_plattform.vorschau import vorschau


@dataclass(frozen=True)
class Stammdaten:
    messprogramm: str
    versuch: str
    auftrag: str | None
    projekt: str | None
    pruefling: str | None
    lastzyklus: int | None
    startzeit: datetime | None


@dataclass(frozen=True)
class Untersuchung:
    stammdaten: Stammdaten
    kennwerte: Ergebnis
    vorschau: bytes


@dataclass(frozen=True)
class Quarantaene:
    grund: str
    stammdaten: Stammdaten | None = None  # soweit die Datei schon zugeordnet werden konnte


def _text(wert: Wert) -> str | None:
    """Kennungen sind Text, auch wenn ein Messprogramm sie als Zahl schreibt."""
    if wert is None or wert == "":
        return None
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    return str(wert)


def _ganzzahl(wert: Wert) -> int | None:
    try:
        return int(float(wert)) if wert is not None else None
    except ValueError:
        return None


def untersuche(pfad: Path, pruefstand: str) -> Untersuchung | Quarantaene:
    """pruefstand ist der Prüfstand aus dem Schlüssel, unter dem die Datei abgelegt wurde."""
    if pruefstand == PRUEFSTAND_UNBEKANNT:
        return Quarantaene(
            "Der Schlüssel hat nicht den Aufbau rohdaten/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Datei>"
        )
    try:
        struktur = lies_struktur(pfad)
    except NichtLesbar as fehler:
        return Quarantaene(str(fehler))

    try:
        b = regeln.beschreibe(struktur.eigenschaften, struktur.kanaele)
    except ValueError as fehler:
        return Quarantaene(str(fehler))
    programm = str(b["software"])
    if programm == regeln.UNBEKANNT:
        gruppen = sorted({k["gruppe"] for k in struktur.kanaele})
        return Quarantaene(
            f"Keine Regel passt auf die Datei (Gruppen: {', '.join(gruppen) or 'keine'})"
        )

    im_kopf, versuch = _text(b["pruefstand"]), _text(b["versuch_id"])
    if im_kopf != pruefstand:
        return Quarantaene(
            f"Prüfstand im Schlüssel ({pruefstand}) und im Dateikopf ({im_kopf or 'fehlt'}) "
            "stimmen nicht überein"
        )
    if versuch is None:
        return Quarantaene("Im Dateikopf fehlt der Versuch")
    stammdaten = Stammdaten(
        messprogramm=programm,
        versuch=versuch,
        auftrag=_text(b["auftrag"]),
        projekt=_text(b["projekt"]),
        pruefling=_text(b["pruefling"]),
        lastzyklus=_ganzzahl(b["lastzyklus"]),
        startzeit=als_zeitpunkt(b["startzeit"]),
    )

    try:
        messung = lies_messung(pfad, programm, struktur)
        kennwerte = auswerten(messung.signale, messung.abtastrate_hz)
    except ValueError as fehler:
        return Quarantaene(str(fehler), stammdaten)
    return Untersuchung(stammdaten, kennwerte, vorschau(messung.signale, messung.abtastrate_hz))
