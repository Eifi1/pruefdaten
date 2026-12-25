"""Signale, deren Kennwerte sich von Hand nachrechnen lassen."""

from dataclasses import dataclass

import numpy as np

from pruefdaten_fachlogik import Feld


@dataclass(frozen=True)
class Feder:
    """Ein Prüfling als Feder mit Dämpfer, sinusförmig bewegt: F = k x + d v.

    Daraus folgt von Hand:
      Steifigkeit       k
      Abweichung        Ist minus Soll ist d X w cos(w t)
      Arbeit je Periode pi d w X²
    """

    weg_mm: float = 0.24  # Amplitude X
    steifigkeit: float = 25_000.0  # k in N/mm
    daempfung: float = 300.0 / (0.24 * 2 * np.pi * 2.0)  # d in N s/mm, ergibt 300 N
    frequenz_hz: float = 2.0
    perioden: int = 10
    abtastrate_hz: float = 200.0

    @property
    def w(self) -> float:
        return 2 * np.pi * self.frequenz_hz

    @property
    def zeit(self) -> Feld:
        return (
            np.arange(round(self.perioden / self.frequenz_hz * self.abtastrate_hz))
            / self.abtastrate_hz
        )

    @property
    def daempferkraft(self) -> float:
        return self.daempfung * self.weg_mm * self.w

    def signale(self) -> dict[str, Feld]:
        weg = self.weg_mm * np.sin(self.w * self.zeit)
        geschwindigkeit = self.weg_mm * self.w * np.cos(self.w * self.zeit)
        return {
            "kraft_soll": self.steifigkeit * weg,
            "kraft_ist": self.steifigkeit * weg + self.daempfung * geschwindigkeit,
            "weg": weg,
            "geschwindigkeit": geschwindigkeit,
            "temperatur": np.linspace(23.0, 25.0, len(weg)),
        }


@dataclass(frozen=True)
class Kreis:
    """Ein Regelkreis, dessen Regelgüte sich von Hand nachrechnen lässt.

    Soll ist M + A sin(w t), Ist weicht davon um B cos(w t) ab. Über ganze Perioden folgt:
    RMSE = B / √2, grösste Abweichung = B, R² = 1 - B² / A².
    """

    soll: str
    ist: str
    mittel: float  # M
    amplitude: float  # A
    abweichung: float  # B


KREISE = {
    "weg": Kreis("weg_soll", "weg", 0.0, 0.2, 0.01),
    "drehmoment": Kreis("drehmoment_soll", "drehmoment_ist", 0.0, 400.0, 20.0),
    "druck": Kreis("druck_soll", "druck_ist", 100.0, 80.0, 4.0),
    "temperatur": Kreis("temperatur_soll", "temperatur", 40.0, 30.0, 1.5),
    "feuchte": Kreis("feuchte_soll", "feuchte_ist", 60.0, 25.0, 1.0),
}


def alle_regelkreise(perioden: int = 10, je_periode: int = 100) -> dict[str, Feld]:
    """Weg, Drehmoment, Druck, Temperatur und Feuchte, jeweils Soll und Ist."""
    winkel = 2 * np.pi * np.arange(perioden * je_periode) / je_periode
    signale: dict[str, Feld] = {}
    for k in KREISE.values():
        signale[k.soll] = k.mittel + k.amplitude * np.sin(winkel)
        signale[k.ist] = signale[k.soll] + k.abweichung * np.cos(winkel)
    return signale
