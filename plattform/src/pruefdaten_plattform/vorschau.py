"""Vorschau einer Messdatei: Hüllkurve aus Minimum und Maximum je Abschnitt.

Die Oberfläche zeigt und überlagert damit Zeitreihen, ohne die Messdatei zu laden. Spitzen
gehen nicht verloren, weil jeder Messwert in genau einem Abschnitt liegt. Für Einzelheiten
gibt es die Originaldatei.
"""

import json
from collections.abc import Mapping

import numpy as np

from pruefdaten_fachlogik import Feld
from pruefdaten_fachlogik.verzeichnis import NACH_SIGNAL

FORMAT = 1
HOECHSTENS = 2000  # Abschnitte je Kanal


def huellkurve(werte: Feld, hoechstens: int = HOECHSTENS) -> tuple[Feld, Feld, int]:
    """Minimum und Maximum je Abschnitt und die Zahl der Messwerte je Abschnitt.

    Der letzte Abschnitt kann kürzer sein.
    """
    je_abschnitt = max(1, -(-len(werte) // hoechstens))
    grenzen = np.arange(0, len(werte), je_abschnitt)
    return np.minimum.reduceat(werte, grenzen), np.maximum.reduceat(werte, grenzen), je_abschnitt


def _gerundet(werte: Feld) -> list[float]:
    """Sechs geltende Stellen genügen für ein Diagramm und halten die Datei klein."""
    return [float(f"{wert:.6g}") for wert in werte]


def vorschau(signale: Mapping[str, Feld], abtastrate_hz: float) -> bytes:
    """Die Vorschau aller Signale als JSON."""
    kanaele = {}
    abschnitt_s = 0.0
    for signal, werte in signale.items():
        unten, oben, je_abschnitt = huellkurve(werte)
        abschnitt_s = je_abschnitt / abtastrate_hz
        kanaele[signal] = {
            "einheit": NACH_SIGNAL[signal].einheit,
            "minimum": _gerundet(unten),
            "maximum": _gerundet(oben),
        }
    inhalt = {
        "format": FORMAT,
        "abtastrate_hz": abtastrate_hz,
        "abschnitt_s": abschnitt_s,  # Abschnitt i beginnt bei i * abschnitt_s
        "kanaele": kanaele,
    }
    return json.dumps(inhalt, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
