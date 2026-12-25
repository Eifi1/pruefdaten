"""Schreibt die Prüfdateien. Nur nötig, wenn eine neue Prüfdatei dazukommt.

  uv run python fachlogik/tests/pruefdateien/erzeugen.py
  uv run pruefdateien fachlogik/tests/pruefdateien --bestaetigen "…"

In einem Labor wären es Ausschnitte echter Messungen, deren Kennwerte die
Fachverantwortung bestätigt hat. Hier sind es Signale, die sich von Hand nachrechnen lassen.
"""

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "hilfen"))
from feder import Feder, alle_regelkreise

ORDNER = Path(__file__).parent


def speichere(name: str, abtastrate_hz: float, signale: dict[str, Any]) -> None:
    np.savez_compressed(ORDNER / name, **{"abtastrate_hz": abtastrate_hz, **signale})


def main() -> None:
    feder = Feder()
    signale = feder.signale()
    speichere("feder_mit_daempfer.npz", feder.abtastrate_hz, signale)

    # Wie ein Messprogramm ohne Geschwindigkeit, das mit einfacher Genauigkeit schreibt
    ohne = {k: v.astype(np.float32) for k, v in signale.items() if k != "geschwindigkeit"}
    speichere("ohne_geschwindigkeit.npz", feder.abtastrate_hz, ohne)

    # Rauschen und eine zweite, kleinere Schwingung auf verschobenem Mittelwert
    rng = np.random.default_rng(7)
    gestuft = Feder(perioden=20)
    s = gestuft.signale()
    zusatz = np.where(
        gestuft.zeit >= 5.0, 2000.0 + 2000.0 * np.sin(4 * gestuft.w * gestuft.zeit), 0.0
    )
    for name in ("kraft_soll", "kraft_ist"):
        s[name] = np.where(gestuft.zeit >= 5.0, zusatz, s[name])
    s["kraft_ist"] = s["kraft_ist"] + rng.normal(0, 40.0, len(gestuft.zeit))
    speichere("zwei_laststufen.npz", gestuft.abtastrate_hz, s)

    # Weg, Drehmoment, Druck, Temperatur und Feuchte mit Soll und Ist, 2 Hz
    speichere("alle_regelkreise.npz", 200.0, alle_regelkreise())


if __name__ == "__main__":
    main()
