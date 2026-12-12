"""Kennwerte aus dem Frequenzbereich."""

import numpy as np

from pruefdaten_fachlogik import Feld


def hauptfrequenz(werte: Feld, abtastrate_hz: float) -> float | None:
    """Stärkste Frequenz im Signal in Hz. Leer, wenn das Signal nicht schwingt.

    Die Auflösung ist der Kehrwert der Dauer der Messdatei.
    """
    if len(werte) < 4:
        return None
    wechselanteil = np.asarray(werte, dtype=np.float64) - float(np.mean(werte))
    staerke = np.abs(np.fft.rfft(wechselanteil))
    spitze = int(np.argmax(staerke[1:])) + 1
    if staerke[spitze] <= 1e-9 * len(werte) * max(1.0, float(np.max(np.abs(werte)))):
        return None
    return float(np.fft.rfftfreq(len(werte), d=1 / abtastrate_hz)[spitze])
