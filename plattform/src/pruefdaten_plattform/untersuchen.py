"""Untersucht eine Messdatei, ohne die Datenbank zu kennen.

Ergebnis ist entweder alles, was in die Datenbank und in den Speicher soll, oder der Grund
für die Quarantäne. Dazwischen gibt es nichts: Eine Datei, die sich nur halb auswerten
lässt, geht in die Quarantäne.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from pruefdaten_datenbank.werte import Schritt
from pruefdaten_fachlogik.auswertung import Ergebnis, auswerten
from pruefdaten_plattform import PRUEFSTAND_UNBEKANNT, regeln
from pruefdaten_plattform.lesen import (
    NichtLesbar,
    Struktur,
    als_zeitpunkt,
    lies_messung,
    lies_struktur,
)
from pruefdaten_plattform.regeln import Programm, Wert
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
    lastzyklen_geplant: int | None = None  # so lang soll der Dauerlauf werden


# Die Schritte der Untersuchung, in dieser Reihenfolge. Laden und Schreiben besorgt das
# Verarbeiten, die anderen drei diese Datei.
LADEN: Final = "laden"
ERKENNEN: Final = "erkennen"
VEREINHEITLICHEN: Final = "vereinheitlichen"
RECHNEN: Final = "rechnen"
SCHREIBEN: Final = "schreiben"


@dataclass(frozen=True)
class Zeiten:
    """Wann die Schritte fertig waren. Leer, was nicht erreicht wurde."""

    erkannt_am: datetime | None = None
    vereinheitlicht_am: datetime | None = None
    gerechnet_am: datetime | None = None


@dataclass(frozen=True)
class Untersuchung:
    stammdaten: Stammdaten
    kennwerte: Ergebnis
    vorschau: bytes
    zeiten: Zeiten = field(default_factory=Zeiten)
    struktur: Struktur | None = None  # wie die Datei aufgebaut ist, für die Buchführung
    nicht_zugeordnet: tuple[str, ...] = ()  # Kanäle, die keine Regel kennt


@dataclass(frozen=True)
class Quarantaene:
    grund: str
    stammdaten: Stammdaten | None = None  # soweit die Datei schon zugeordnet werden konnte
    schritt: Schritt = ERKENNEN  # wo die Untersuchung anhielt
    zeiten: Zeiten = field(default_factory=Zeiten)
    struktur: Struktur | None = None
    nicht_zugeordnet: tuple[str, ...] = ()


def _jetzt() -> datetime:
    return datetime.now(UTC)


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


def _nichts(_schritt: Schritt) -> None:
    pass


def untersuche(
    pfad: Path,
    pruefstand: str,
    regeln_hier: Sequence[Programm],
    uhr: Callable[[], datetime] = _jetzt,
    schritt: Callable[[Schritt], None] = _nichts,
) -> Untersuchung | Quarantaene:
    """pruefstand ist der Prüfstand aus dem Schlüssel, unter dem die Datei abgelegt wurde.

    regeln_hier sind die Regeln, wie sie an diesem Prüfstand gelten (Regelwerk.fuer).
    schritt erfährt, welcher Schritt beginnt. So kann der Aufrufer einen technischen Fehler,
    der hier hindurchgeht, dem richtigen Schritt zuordnen.
    """
    schritt(ERKENNEN)
    if pruefstand == PRUEFSTAND_UNBEKANNT:
        return Quarantaene(
            "Der Schlüssel hat nicht den Aufbau rohdaten/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Datei>"
        )
    try:
        struktur = lies_struktur(pfad)
    except NichtLesbar as fehler:
        return Quarantaene(str(fehler))

    try:
        b = regeln.beschreibe(struktur.eigenschaften, struktur.kanaele, regeln_hier)
    except ValueError as fehler:
        return Quarantaene(str(fehler), struktur=struktur)
    programm = str(b["software"])
    if programm == regeln.UNBEKANNT:
        gruppen = sorted({k["gruppe"] for k in struktur.kanaele})
        return Quarantaene(
            f"Keine Regel passt auf die Datei (Gruppen: {', '.join(gruppen) or 'keine'})",
            struktur=struktur,
        )
    regel = next(p for p in regeln_hier if p.name == programm)
    ohne_regel = tuple(regeln.nicht_zugeordnet(regel, struktur.kanaele))

    im_kopf, versuch = _text(b["pruefstand"]), _text(b["versuch_id"])
    if im_kopf != pruefstand:
        return Quarantaene(
            f"Prüfstand im Schlüssel ({pruefstand}) und im Dateikopf ({im_kopf or 'fehlt'}) "
            "stimmen nicht überein",
            struktur=struktur,
            nicht_zugeordnet=ohne_regel,
        )
    if versuch is None:
        return Quarantaene(
            "Im Dateikopf fehlt der Versuch", struktur=struktur, nicht_zugeordnet=ohne_regel
        )
    stammdaten = Stammdaten(
        messprogramm=programm,
        versuch=versuch,
        auftrag=_text(b["auftrag"]),
        projekt=_text(b["projekt"]),
        pruefling=_text(b["pruefling"]),
        lastzyklus=_ganzzahl(b["lastzyklus"]),
        startzeit=als_zeitpunkt(b["startzeit"]),
        lastzyklen_geplant=_ganzzahl(b["lastzyklen_geplant"]),
    )

    erkannt = uhr()

    schritt(VEREINHEITLICHEN)
    try:
        messung = lies_messung(pfad, regel, struktur)
    except ValueError as fehler:
        zeiten = Zeiten(erkannt)
        return Quarantaene(str(fehler), stammdaten, VEREINHEITLICHEN, zeiten, struktur, ohne_regel)
    vereinheitlicht = uhr()

    schritt(RECHNEN)
    try:
        kennwerte = auswerten(messung.signale, messung.abtastrate_hz)
    except ValueError as fehler:
        zeiten = Zeiten(erkannt, vereinheitlicht)
        return Quarantaene(str(fehler), stammdaten, RECHNEN, zeiten, struktur, ohne_regel)
    huellen = vorschau(messung.signale, messung.abtastrate_hz)
    zeiten = Zeiten(erkannt, vereinheitlicht, uhr())
    return Untersuchung(stammdaten, kennwerte, huellen, zeiten, struktur, ohne_regel)
