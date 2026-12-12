"""Kennwerte, die jeder Kanal hat."""

from dataclasses import dataclass

from pruefdaten_fachlogik import Feld


@dataclass(frozen=True)
class Grundkennwerte:
    minimum: float
    maximum: float
    mittelwert: float
    anzahl_werte: int


def grundkennwerte(werte: Feld) -> Grundkennwerte:
    if len(werte) == 0:
        raise ValueError("Ein Kanal ohne Werte hat keine Kennwerte")
    return Grundkennwerte(
        minimum=float(werte.min()),
        maximum=float(werte.max()),
        mittelwert=float(werte.mean()),
        anzahl_werte=len(werte),
    )
