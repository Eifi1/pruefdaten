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

    @property
    def bezeichnung(self) -> str:
        """Der Name für Menschen: die Messgrösse, bei Soll und Ist mit dem Zusatz."""
        return f"{self.messgroesse} {_ROLLEN[self.rolle]}" if self.rolle else self.messgroesse


@dataclass(frozen=True)
class Kennwertart:
    """Ein Kennwert der schmalen Tabelle. einheit leer bedeutet: wie der Kanal."""

    name: str
    bezeichnung: str  # der Name für Menschen
    beschreibung: str
    einheit: str | None = None


@dataclass(frozen=True)
class Regelkreis:
    """Ein Soll-Ist-Paar. Die Grenzen gelten für die Profillaufüberwachung je Lastzyklus."""

    name: str
    soll_signal: str
    ist_signal: str
    einheit: str
    r2_mindestens: float = 0.995
    abweichung_hoechstens: float = 0.10  # grösste Abweichung, als Anteil der Soll-Amplitude


@dataclass(frozen=True)
class Klassierung:
    """Feste Klassen für das Kollektiv einer Messgrösse.

    Klassiert werden die Werte, zwischen denen ein Schwingspiel läuft. Kollektive lassen
    sich nur addieren, wenn alle mit denselben Grenzen gezählt wurden. Neue Grenzen sind
    deshalb eine neue Fassung und nie eine Änderung der alten.
    """

    messgroesse: str
    einheit: str
    fassung: int
    klassenbreite: float
    groesster_betrag: float

    @property
    def hysterese(self) -> float:
        """Schwankungen unter einer Klassenbreite gelten als Rauschen."""
        return self.klassenbreite

    @property
    def grenzen(self) -> Feld:
        """Symmetrisch um null, die Klassen liegen mittig auf Vielfachen der Klassenbreite.

        So fällt ein Wert von 6000 N in die Mitte einer Klasse und nicht auf eine Grenze,
        wo Rauschen ihn auf zwei Klassen verteilen würde.
        """
        je_seite = round(self.groesster_betrag / self.klassenbreite)
        return (np.arange(2 * je_seite + 2) - je_seite - 0.5) * self.klassenbreite


_ROLLEN = {"soll": "Soll", "ist": "Ist"}

KANAELE = [
    Kanal("kraft_soll", "Kraft", "N", rolle="soll"),
    Kanal("kraft_ist", "Kraft", "N", rolle="ist"),
    Kanal("weg_soll", "Weg", "mm", rolle="soll"),
    Kanal("weg", "Weg", "mm", rolle="ist"),
    Kanal("geschwindigkeit", "Geschwindigkeit", "mm/s"),
    Kanal("drehmoment_soll", "Drehmoment", "Nm", rolle="soll"),
    Kanal("drehmoment_ist", "Drehmoment", "Nm", rolle="ist"),
    Kanal("druck_soll", "Druck", "bar", rolle="soll"),
    Kanal("druck_ist", "Druck", "bar", rolle="ist"),
    Kanal("temperatur_soll", "Temperatur", "°C", rolle="soll"),
    Kanal("temperatur", "Temperatur", "°C", rolle="ist"),
    Kanal("feuchte_soll", "Feuchte", "%", rolle="soll"),  # relative Feuchte
    Kanal("feuchte_ist", "Feuchte", "%", rolle="ist"),
    Kanal("leistung", "Leistung", "W", art="berechnet"),
]
NACH_SIGNAL = {k.signal: k for k in KANAELE}

KENNWERTARTEN = [
    Kennwertart("hauptfrequenz", "Hauptfrequenz", "Stärkste Frequenz im Signal", einheit="Hz"),
]

# Die Kennwerte, die jeder Kanal hat (breite Tabelle), mit ihren Namen für Menschen
GRUNDKENNWERTE = {"minimum": "Minimum", "maximum": "Maximum", "mittelwert": "Mittelwert"}
KENNWERTNAMEN = GRUNDKENNWERTE | {a.name: a.bezeichnung for a in KENNWERTARTEN}

REGELKREISE = [
    Regelkreis("kraft", soll_signal="kraft_soll", ist_signal="kraft_ist", einheit="N"),
    Regelkreis("weg", soll_signal="weg_soll", ist_signal="weg", einheit="mm"),
    Regelkreis("drehmoment", "drehmoment_soll", "drehmoment_ist", einheit="Nm"),
    Regelkreis("druck", soll_signal="druck_soll", ist_signal="druck_ist", einheit="bar"),
    Regelkreis("temperatur", "temperatur_soll", "temperatur", einheit="°C"),
    Regelkreis("feuchte", soll_signal="feuchte_soll", ist_signal="feuchte_ist", einheit="%"),
]

KLASSIERUNGEN = [
    Klassierung("Kraft", "N", fassung=1, klassenbreite=1000.0, groesster_betrag=10_000.0),
    Klassierung("Drehmoment", "Nm", fassung=1, klassenbreite=50.0, groesster_betrag=1000.0),
    Klassierung("Druck", "bar", fassung=1, klassenbreite=10.0, groesster_betrag=300.0),
]
KLASSIERUNG_NACH_MESSGROESSE = {k.messgroesse: k for k in KLASSIERUNGEN}
