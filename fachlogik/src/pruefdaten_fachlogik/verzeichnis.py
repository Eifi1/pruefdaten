"""Was die Fachlogik kennt: Kanäle, Kennwertarten, Regelkreise und Klassen.

Das Verzeichnis ist Daten, kein Code. Die Plattform füllt daraus die Dimensionen. Je
Messgrösse gilt eine Einheit, und in dieser Einheit erwartet die Fachlogik die Signale.
"""

from dataclasses import dataclass

import numpy as np

from pruefdaten_fachlogik import Feld


@dataclass(frozen=True)
class Kanal:
    signal: str
    messgroesse: str
    einheit: str
    rolle: str | None = None  # "soll" oder "ist"
    art: str = "gemessen"  # oder "berechnet"


@dataclass(frozen=True)
class Kennwertart:
    """Ein Kennwert der schmalen Tabelle. einheit leer bedeutet: wie der Kanal."""

    name: str
    beschreibung: str
    einheit: str | None = None


@dataclass(frozen=True)
class Regelkreis:
    name: str
    soll_signal: str
    ist_signal: str
    einheit: str


@dataclass(frozen=True)
class Klassierung:
    """Feste Klassengrenzen für das Kollektiv einer Messgrösse.

    Kollektive lassen sich nur addieren, wenn alle mit denselben Grenzen gezählt wurden.
    Neue Grenzen sind deshalb eine neue Fassung und nie eine Änderung der alten.
    """

    messgroesse: str
    einheit: str
    fassung: int
    klassenbreite: float
    groesste_schwingbreite: float

    @property
    def hysterese(self) -> float:
        """Schwankungen unter einer Klassenbreite gelten als Rauschen."""
        return self.klassenbreite

    @property
    def grenzen_schwingbreite(self) -> Feld:
        """Die Klassen liegen mittig auf Vielfachen der Klassenbreite.

        So fällt eine Schwingbreite von 12 000 N in die Mitte einer Klasse und nicht auf
        eine Grenze, wo Rauschen sie auf zwei Klassen verteilen würde.
        """
        anzahl = round(self.groesste_schwingbreite / self.klassenbreite)
        return (np.arange(anzahl + 1) + 0.5) * self.klassenbreite

    @property
    def grenzen_mittelwert(self) -> Feld:
        """Symmetrisch um null, der Mittelwert null liegt in der Mitte einer Klasse."""
        anzahl = round(self.groesste_schwingbreite / self.klassenbreite)
        return (np.arange(anzahl + 2) - (anzahl + 1) / 2) * self.klassenbreite


KANAELE = [
    Kanal("kraft_soll", "Kraft", "N", rolle="soll"),
    Kanal("kraft_ist", "Kraft", "N", rolle="ist"),
    Kanal("weg", "Weg", "mm"),
    Kanal("geschwindigkeit", "Geschwindigkeit", "mm/s"),
    Kanal("temperatur", "Temperatur", "°C"),
    Kanal("leistung", "Leistung", "W", art="berechnet"),
]
NACH_SIGNAL = {k.signal: k for k in KANAELE}

KENNWERTARTEN = [
    Kennwertart("hauptfrequenz", "Stärkste Frequenz im Signal", einheit="Hz"),
]

REGELKREISE = [
    Regelkreis("kraft", soll_signal="kraft_soll", ist_signal="kraft_ist", einheit="N"),
]

KLASSIERUNGEN = [
    Klassierung("Kraft", "N", fassung=1, klassenbreite=1000.0, groesste_schwingbreite=20_000.0),
]
KLASSIERUNG_NACH_MESSGROESSE = {k.messgroesse: k for k in KLASSIERUNGEN}
