"""Kennwerte eines Versuchs aus den vereinheitlichten Signalen. Reine Numerik mit numpy."""

from typing import TypedDict

import numpy as np
import numpy.typing as npt

type Feld = npt.NDArray[np.floating]


class Kennwerte(TypedDict):
    punkte: int
    dauer_s: float
    abtastrate_hz: float
    kraft_max_n: float
    kraft_min_n: float
    lastamplitude_n: float
    zyklen: int
    frequenz_hz: float
    weg_spanne_mm: float
    temperatur_ende_c: float


def zyklen_zaehlen(kraft: Feld, anteil: float = 0.5) -> int:
    """Lastzyklen mit Hysterese zählen.

    Ein Zyklus zählt, wenn die Kraft die obere Schwelle erreicht, nachdem sie zuvor unter
    der unteren Schwelle lag. Die Schwellen liegen bei +/- anteil der Amplitude um den Mittelwert.
    Ein einfacher Nulldurchgang würde durch Messrauschen mehrfach zählen.
    """
    if len(kraft) == 0:
        return 0
    mitte = (kraft.max() + kraft.min()) / 2
    amplitude = (kraft.max() - kraft.min()) / 2
    if amplitude == 0:
        return 0
    oben = kraft > mitte + anteil * amplitude
    unten = kraft < mitte - anteil * amplitude
    # Zustand je Messpunkt: +1 oben, -1 unten, 0 dazwischen. Dazwischen gilt der letzte Zustand.
    zustand = np.where(oben, 1, np.where(unten, -1, 0))
    gesetzt = zustand[zustand != 0]
    if len(gesetzt) == 0:
        return 0
    # Gezählt wird jede Lastspitze: jeder Wechsel von unten nach oben, dazu die erste
    # Spitze, wenn der Versuch mit steigender Last beginnt.
    wechsel_nach_oben = (gesetzt[1:] == 1) & (gesetzt[:-1] == -1)
    return int(wechsel_nach_oben.sum()) + int(gesetzt[0] == 1)


def kennwerte(zeit: Feld, kraft: Feld, weg: Feld, temperatur: Feld) -> Kennwerte:
    """Kennwerte eines Versuchs. Die Felder müssen nach der Zeit sortiert sein."""
    dauer = float(zeit[-1] - zeit[0])
    schritt = float(np.median(np.diff(zeit)))
    zyklen = zyklen_zaehlen(kraft)
    ende = max(1, len(temperatur) // 20)  # letzte 5 % der Laufzeit
    return {
        "punkte": len(zeit),
        "dauer_s": dauer,
        "abtastrate_hz": round(1 / schritt, 3),
        "kraft_max_n": float(kraft.max()),
        "kraft_min_n": float(kraft.min()),
        "lastamplitude_n": float((kraft.max() - kraft.min()) / 2),
        "zyklen": zyklen,
        "frequenz_hz": round(zyklen / dauer, 3) if dauer > 0 else 0.0,
        "weg_spanne_mm": float(weg.max() - weg.min()),
        "temperatur_ende_c": float(temperatur[-ende:].mean()),
    }
