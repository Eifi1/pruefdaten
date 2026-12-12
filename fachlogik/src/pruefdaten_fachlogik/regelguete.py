"""Wie gut der Istwert dem Sollwert folgt."""

from dataclasses import dataclass

import numpy as np

from pruefdaten_fachlogik import Feld


@dataclass(frozen=True)
class Regelguete:
    mae: float  # mittlere absolute Abweichung
    rmse: float  # Wurzel der mittleren quadratischen Abweichung
    groesste_abweichung: float
    r2: float | None  # leer bei konstantem Sollwert
    anzahl_werte: int


def regelguete(soll: Feld, ist: Feld) -> Regelguete:
    """MAE und RMSE statt der rohen Summen, weil diese mit der Länge der Messdatei wachsen.

    R² vergleicht die Abweichung mit der Schwankung des Sollwerts. Bei konstantem Sollwert
    gibt es keine Schwankung, R² sagt dann nichts aus und bleibt leer.
    """
    if len(soll) != len(ist):
        raise ValueError("Soll und Ist haben verschieden viele Werte")
    if len(soll) == 0:
        raise ValueError("Ohne Werte gibt es keine Regelgüte")
    abweichung = np.asarray(ist, dtype=np.float64) - np.asarray(soll, dtype=np.float64)
    schwankung = float(np.sum((soll - np.mean(soll)) ** 2))
    quadratsumme = float(np.sum(abweichung**2))
    konstant = schwankung <= 1e-12 * max(1.0, float(np.sum(np.square(soll))))
    return Regelguete(
        mae=float(np.mean(np.abs(abweichung))),
        rmse=float(np.sqrt(np.mean(abweichung**2))),
        groesste_abweichung=float(np.max(np.abs(abweichung))),
        r2=None if konstant else 1 - quadratsumme / schwankung,
        anzahl_werte=len(soll),
    )
