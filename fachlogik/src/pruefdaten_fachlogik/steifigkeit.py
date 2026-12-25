"""Steifigkeit aus Kraft und Weg."""

import numpy as np

from pruefdaten_fachlogik import Feld


def steifigkeit(kraft_n: Feld, weg_mm: Feld) -> float | None:
    """Steigung der Ausgleichsgeraden von Kraft über Weg in N/mm."""
    if float(np.ptp(weg_mm)) == 0.0:
        return None
    return float(np.polyfit(np.asarray(weg_mm, np.float64), np.asarray(kraft_n, np.float64), 1)[0])
