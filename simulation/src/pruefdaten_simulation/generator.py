"""Simulierter Prüfstand: schreibt Dauerläufe als TDMS-Dateien, wie Messrechner es tun.

Vier Prüfstände mit je einem anderen Messprogramm fahren je einen Dauerlauf. Je Prüfstand
entsteht ein Ordner, als wäre es die Platte des Messrechners. Auf Wunsch kommen Störfälle
dazu, mit denen Übergabedienst und Plattform umgehen müssen.

Gleiche Eingabe ergibt gleiche Dateien, Byte für Byte.
"""

import argparse
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from pruefdaten_simulation.modell import Dauerlauf
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

ZIEL = Path("daten/messrechner")
START = datetime(2026, 3, 4, 8, 0, 0)
STOERFAELLE = {
    "abbruch": "P1 bricht den nächsten Lastzyklus ab, die .tmp-Datei bleibt liegen",
    "nachlieferung": "P2 schreibt den ersten Lastzyklus mit anderem Inhalt noch einmal",
    "doppelt": "P3 schreibt den ersten Lastzyklus mit gleichem Inhalt noch einmal",
    "unbekannt": "P4 schreibt eine Datei eines Messprogramms, das keine Regel kennt",
    "kanal-fehlt": "P3 schreibt den nächsten Lastzyklus ohne Temperatur",
}


def dauerlaeufe(gesamt: int) -> list[Dauerlauf]:
    """Je Prüfstand ein Dauerlauf mit gesamt geplanten Lastzyklen."""
    plan = [
        ("P1", "RigControl", "A-2026-017", "PR-101", "PL-4711", 6000.0, 2.0),
        ("P2", "TestSuite", "A-2026-018", "PR-101", "PL-4712", 4000.0, 5.0),
        ("P3", "DuraLab", "A-2026-021", "PR-102", "PL-5020", 8000.0, 2.0),
        ("P5", "AxisLab", "A-2026-024", "PR-103", "PL-6001", 5000.0, 2.0),
    ]
    return [
        Dauerlauf(
            pruefstand=pruefstand,
            programm=programm,
            auftrag=auftrag,
            projekt=projekt,
            versuch=f"{pruefstand}-V001",
            pruefling=pruefling,
            lastamplitude_n=amplitude,
            frequenz_hz=frequenz,
            lastzyklen=gesamt,
            start=START,
        )
        for pruefstand, programm, auftrag, projekt, pruefling, amplitude, frequenz in plan
    ]


def zufall(seed: int, d: Dauerlauf, nr: int, variante: int = 0) -> np.random.Generator:
    """Eigener Startwert je Datei: Die Reihenfolge des Schreibens ändert den Inhalt nicht."""
    return np.random.default_rng([seed, int(d.pruefstand[1:]), nr, variante])


def main() -> None:
    ap = argparse.ArgumentParser(description="Simulierter Prüfstand: Dauerläufe als TDMS-Dateien.")
    ap.add_argument("--ziel", type=Path, default=ZIEL, help=f"Ordner der Messrechner ({ZIEL})")
    ap.add_argument("--von", type=int, default=1, help="erster Lastzyklus (1)")
    ap.add_argument("--bis", type=int, default=5, help="letzter Lastzyklus (5)")
    ap.add_argument("--gesamt", type=int, default=20, help="geplante Länge des Dauerlaufs (20)")
    ap.add_argument("--tempo", type=float, default=0.0, help="Sekunden zwischen zwei Stücken (0)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--stoerfall",
        action="append",
        default=[],
        choices=sorted(STOERFAELLE),
        help="; ".join(f"{k}: {v}" for k, v in STOERFAELLE.items()),
    )
    a = ap.parse_args()

    def pause() -> None:
        time.sleep(a.tempo)

    p1, p2, p3, p5 = dauerlaeufe(a.gesamt)
    for nr in range(a.von, a.bis + 1):
        for d in (p1, p2, p3, p5):
            pfad = schreibe_lastzyklus(
                d, nr, a.ziel / d.pruefstand, zufall(a.seed, d, nr), pause=pause
            )
            print(f"{pfad}  ({d.programm}, {pfad.stat().st_size / 1e6:.2f} MB)")

    for name in a.stoerfall:
        if name == "abbruch":
            nr = a.bis + 1
            pfad = schreibe_lastzyklus(
                p1, nr, a.ziel / "P1", zufall(a.seed, p1, nr), pause=pause, abbruch_nach=2
            )
        elif name == "nachlieferung":
            pfad = schreibe_lastzyklus(p2, a.von, a.ziel / "P2", zufall(a.seed, p2, a.von, 1))
        elif name == "doppelt":
            pfad = schreibe_lastzyklus(p3, a.von, a.ziel / "P3", zufall(a.seed, p3, a.von))
        elif name == "unbekannt":
            pfad = schreibe_fremd(a.ziel / "P4", np.random.default_rng([a.seed, 4]))
        else:
            nr = a.bis + 1
            pfad = schreibe_lastzyklus(
                p3, nr, a.ziel / "P3", zufall(a.seed, p3, nr), ohne=frozenset({"temperatur"})
            )
        print(f"{pfad}  (Störfall {name})")


if __name__ == "__main__":
    main()
