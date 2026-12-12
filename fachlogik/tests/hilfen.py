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
