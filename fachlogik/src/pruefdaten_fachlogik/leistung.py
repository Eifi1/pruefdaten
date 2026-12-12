"""Leistung und Arbeit aus Kraft und Geschwindigkeit."""

import numpy as np

from pruefdaten_fachlogik import Feld


def leistung(kraft_n: Feld, geschwindigkeit_mm_s: Feld) -> Feld:
    """Leistung in W. Sie ist ein berechneter Kanal und bekommt Grundkennwerte wie jeder andere."""
    if len(kraft_n) != len(geschwindigkeit_mm_s):
        raise ValueError("Kraft und Geschwindigkeit haben verschieden viele Werte")
    produkt = np.asarray(kraft_n, dtype=np.float64) * np.asarray(geschwindigkeit_mm_s, np.float64)
    return produkt / 1000.0  # N mm/s = mW


def arbeit(leistung_w: Feld, abtastrate_hz: float) -> float:
    """Arbeit in J über die ganze Messdatei: Summe der Leistung mal Abtastschritt.

    Sie ist damit gleich der mittleren Leistung mal der Dauer.
    """
    return float(np.sum(leistung_w)) / abtastrate_hz
