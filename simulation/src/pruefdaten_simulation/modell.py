"""Was ein Dauerlauf auf dem simulierten Prüfstand misst.

Begriffe: Ein Dauerlauf besteht aus Lastzyklen. Jeder Lastzyklus ist eine Messdatei.
In einem Lastzyklus liegen viele Schwingspiele, also einzelne Schwingungen der Last.

Alle Werte sind erfunden.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import numpy.typing as npt

type Feld = npt.NDArray[np.float64]

STEIFIGKEIT_N_JE_MM = 25_000.0


@dataclass(frozen=True)
class Dauerlauf:
    pruefstand: str
    programm: str
    auftrag: str
    projekt: str
    versuch: str
    pruefling: str
    lastamplitude_n: float
    frequenz_hz: float
    lastzyklen: int  # geplante Länge des Dauerlaufs
    start: datetime
    dauer_s: float = 20.0  # Dauer eines Lastzyklus
    pause_s: float = 10.0  # Pause zwischen zwei Lastzyklen

    def beginn(self, nr: int) -> datetime:
        """Startzeit des Lastzyklus nr (ab 1)."""
        return self.start + timedelta(seconds=(nr - 1) * (self.dauer_s + self.pause_s))

    def fortschritt(self, nr: int) -> float:
        """0 beim ersten Lastzyklus, 1 beim letzten geplanten."""
        return (nr - 1) / max(1, self.lastzyklen - 1)


@dataclass(frozen=True)
class Signale:
    zeit: Feld  # s, ab Beginn des Lastzyklus
    kraft_soll: Feld  # N
    kraft_ist: Feld  # N
    weg: Feld  # mm
    geschwindigkeit: Feld  # mm/s
    temperatur: Feld  # °C
    schwingspiel: npt.NDArray[np.int32]  # Zähler, läuft über den ganzen Dauerlauf


def signale(
    d: Dauerlauf, nr: int, abtastrate_hz: int, rng: np.random.Generator, regelfehler: float = 0.0
) -> Signale:
    """Die Signale des Lastzyklus nr. Über den Dauerlauf altert der Prüfling.

    regelfehler lässt den Regler schlechter folgen: Er verliert so viel an Amplitude und
    hinkt dreimal so viel im Bogenmass nach. 0.1 reisst die Grenzen der Regelgüte.
    """
    n = int(d.dauer_s * abtastrate_hz)
    zeit = np.arange(n) / abtastrate_hz
    phase = 2 * np.pi * d.frequenz_hz * zeit
    alter = d.fortschritt(nr)

    kraft_soll = d.lastamplitude_n * np.sin(phase)
    # Der Regler folgt dem Sollwert mit kleinem Verzug und erreicht die Amplitude nicht ganz
    kraft_ist = (0.99 - regelfehler) * d.lastamplitude_n * np.sin(phase - 0.03 - 3 * regelfehler)
    kraft_ist += rng.normal(0, 0.005 * d.lastamplitude_n, n)

    # Die Steifigkeit sinkt und das Spiel wächst von Lastzyklus zu Lastzyklus
    steifigkeit = STEIFIGKEIT_N_JE_MM * (1 - 0.2 * alter)
    spiel_mm = 0.01 + 0.04 * alter
    weg_glatt = kraft_ist / steifigkeit + spiel_mm * np.tanh(kraft_ist / (0.05 * d.lastamplitude_n))
    weg = weg_glatt + rng.normal(0, 0.002, n)
    geschwindigkeit = np.gradient(weg_glatt, zeit) + rng.normal(0, 0.05, n)

    # Die Temperatur steigt über den ganzen Dauerlauf und nähert sich einem Endwert
    seit_start = (nr - 1) * (d.dauer_s + d.pause_s) + zeit
    gesamt = d.lastzyklen * (d.dauer_s + d.pause_s)
    temperatur = 23 + 18 * (1 - np.exp(-seit_start / (0.4 * gesamt))) + rng.normal(0, 0.05, n)

    je_lastzyklus = int(d.dauer_s * d.frequenz_hz)
    schwingspiel = (np.floor(zeit * d.frequenz_hz) + (nr - 1) * je_lastzyklus).astype(np.int32)
    return Signale(zeit, kraft_soll, kraft_ist, weg, geschwindigkeit, temperatur, schwingspiel)
