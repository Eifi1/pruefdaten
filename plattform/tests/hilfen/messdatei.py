"""Messwerte und Dateikopf für die kleinen Messdateien der Tests."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

STEIFIGKEIT_N_JE_MM = 25_000.0
KOPF: dict[str, Any] = {
    "Pruefstand": "P1",
    "Auftrag": "A-2026-017",
    "Projekt": "PR-101",
    "Versuch": "P1-V001",
    "Pruefling": "PL-4711",
    "Lastzyklus": 3,
    "Lastzyklen_geplant": 20,
    "Startzeit": "2026-03-04T08:01:00",
}

type Schreiber = Callable[..., Path]


def messwerte(abtastrate_hz: float = 1000.0, dauer_s: float = 4.0) -> dict[str, Any]:
    """Zwei Hertz, 6000 N, eine Feder ohne Dämpfung. Der Istwert erreicht 98 % des Sollwerts."""
    zeit = np.arange(int(dauer_s * abtastrate_hz)) / abtastrate_hz
    soll = 6000.0 * np.sin(2 * np.pi * 2.0 * zeit)
    ist = 0.98 * soll
    weg = ist / STEIFIGKEIT_N_JE_MM
    return {
        "zeit": zeit,
        "kraft_soll": soll,
        "kraft_ist": ist,
        "weg": weg,
        "geschwindigkeit": np.gradient(weg, zeit),
        "temperatur": np.full_like(zeit, 23.5),
    }
