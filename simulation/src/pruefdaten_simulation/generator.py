"""Erzeugt synthetische Prüfstandsdaten als TDMS-Dateien.

Drei erfundene Prüfstandsprogramme schreiben dieselbe Messung (Kraft, Weg, Temperatur
eines Dauerlaufs) in drei verschiedenen Formen. Genau diese Uneinheitlichkeit muss die
Plattform später auflösen:

  RigControl  Gruppe "Messung", deutsche Kanalnamen, eigener Zeitkanal, float64, 1000 Hz
  TestSuite   Gruppe "Data", englische Kanalnamen, Zeit als Waveform-Eigenschaft
              (wf_start_offset, wf_increment), float32, 500 Hz
  DuraLab     Gruppe "raw", Kurznamen, eigener Zeitkanal, zusätzlich Zyklenzähler, 2000 Hz

Alle Werte sind erfunden. Es gibt keine Firmendaten in diesem Projekt.
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from nptdms import ChannelObject, RootObject, TdmsWriter

LANDING = Path("data/landing")


@dataclass(frozen=True)
class Versuch:
    """Ein Dauerlauf auf einem Prüfstand."""

    pruefstand: str
    software: str
    versuch_id: str
    pruefling: str
    lastamplitude_n: float
    frequenz_hz: float
    dauer_s: float


def signale(
    v: Versuch, abtastrate_hz: int, rng: np.random.Generator
) -> dict[str, npt.NDArray[Any]]:
    """Zeit, Kraft, Weg, Temperatur und Zyklenzähler eines Versuchs."""
    n = int(v.dauer_s * abtastrate_hz)
    zeit = np.arange(n) / abtastrate_hz
    phase = 2 * np.pi * v.frequenz_hz * zeit
    kraft = v.lastamplitude_n * np.sin(phase) + rng.normal(0, 0.01 * v.lastamplitude_n, n)
    # Weg folgt der Kraft über eine Steifigkeit, mit etwas Spiel, das über die Laufzeit wächst
    spiel = 0.02 * zeit / v.dauer_s
    weg = kraft / 25_000 + spiel * np.sign(np.sin(phase)) + rng.normal(0, 0.002, n)
    # Temperatur steigt mit der Laufzeit an und nähert sich einem Endwert
    temperatur = 23 + 18 * (1 - np.exp(-zeit / (0.4 * v.dauer_s))) + rng.normal(0, 0.05, n)
    zyklus = np.floor(zeit * v.frequenz_hz).astype(np.int32)
    return {"zeit": zeit, "kraft": kraft, "weg": weg, "temperatur": temperatur, "zyklus": zyklus}


def schreibe_rigcontrol(v: Versuch, pfad: Path, rng: np.random.Generator) -> None:
    s = signale(v, 1000, rng)
    gruppe = "Messung"
    with TdmsWriter(pfad) as w:
        w.write_segment(
            [
                RootObject(
                    properties={
                        "Pruefstand": v.pruefstand,
                        "Versuch": v.versuch_id,
                        "Pruefling": v.pruefling,
                    }
                ),
                ChannelObject(gruppe, "Zeit_s", s["zeit"]),
                ChannelObject(gruppe, "Kraft_N", s["kraft"], properties={"Einheit": "N"}),
                ChannelObject(gruppe, "Weg_mm", s["weg"], properties={"Einheit": "mm"}),
                ChannelObject(gruppe, "Temp_C", s["temperatur"], properties={"Einheit": "°C"}),
            ]
        )


def schreibe_testsuite(v: Versuch, pfad: Path, rng: np.random.Generator) -> None:
    rate = 500
    s = signale(v, rate, rng)
    gruppe = "Data"
    # Kein Zeitkanal: Startzeit und Schrittweite stehen als Eigenschaft am Kanal (Waveform)
    wf = {"wf_start_offset": 0.0, "wf_increment": 1 / rate}
    with TdmsWriter(pfad) as w:
        w.write_segment(
            [
                RootObject(
                    properties={
                        "rig": v.pruefstand,
                        "test_id": v.versuch_id,
                        "specimen": v.pruefling,
                    }
                ),
                ChannelObject(
                    gruppe,
                    "Force",
                    s["kraft"].astype(np.float32),
                    properties={"unit_string": "N", **wf},
                ),
                ChannelObject(
                    gruppe,
                    "Displacement",
                    s["weg"].astype(np.float32),
                    properties={"unit_string": "mm", **wf},
                ),
                ChannelObject(
                    gruppe,
                    "Temperature",
                    s["temperatur"].astype(np.float32),
                    properties={"unit_string": "degC", **wf},
                ),
            ]
        )


def schreibe_duralab(v: Versuch, pfad: Path, rng: np.random.Generator) -> None:
    s = signale(v, 2000, rng)
    gruppe = "raw"
    with TdmsWriter(pfad) as w:
        w.write_segment(
            [
                RootObject(
                    properties={"Station": v.pruefstand, "Run": v.versuch_id, "Part": v.pruefling}
                ),
                ChannelObject(gruppe, "t", s["zeit"]),
                ChannelObject(gruppe, "F", s["kraft"]),
                ChannelObject(gruppe, "s", s["weg"]),
                ChannelObject(gruppe, "T", s["temperatur"]),
                ChannelObject(gruppe, "cycle", s["zyklus"]),
            ]
        )


SCHREIBER: dict[str, Callable[[Versuch, Path, np.random.Generator], None]] = {
    "RigControl": schreibe_rigcontrol,
    "TestSuite": schreibe_testsuite,
    "DuraLab": schreibe_duralab,
}


def versuchsplan(rng: np.random.Generator, ab: int = 1, laeufe: int = 3) -> list[Versuch]:
    """Sechs Prüfstände, je zwei pro Programm, mit den Läufen ab ... ab+laeufe-1."""
    staende = [
        ("PS01", "RigControl"),
        ("PS02", "RigControl"),
        ("PS03", "TestSuite"),
        ("PS04", "TestSuite"),
        ("PS05", "DuraLab"),
        ("PS06", "DuraLab"),
    ]
    plan = []
    for pruefstand, software in staende:
        for lauf in range(ab, ab + laeufe):
            plan.append(
                Versuch(
                    pruefstand=pruefstand,
                    software=software,
                    versuch_id=f"{pruefstand}-V{lauf:03d}",
                    pruefling=f"LG-{rng.integers(1000, 9999)}",
                    lastamplitude_n=float(rng.choice([4000, 6000, 8000])),
                    frequenz_hz=float(rng.choice([2, 5])),
                    dauer_s=20.0,
                )
            )
    return plan


def schreibe_fremd(ziel: Path, rng: np.random.Generator) -> Path:
    """Eine Datei eines Programms, das keine Regel kennt. Sie muss in der Quarantäne landen."""
    ordner = ziel / "PS07"
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / "PS07-V001.tdms"
    with TdmsWriter(pfad) as w:
        w.write_segment(
            [
                RootObject(properties={"bench": "PS07"}),
                ChannelObject("Log", "load", rng.normal(0, 1, 1000)),
                ChannelObject("Log", "stroke", rng.normal(0, 1, 1000)),
            ]
        )
    return pfad


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Synthetische Prüfstandsdaten als TDMS-Dateien erzeugen."
    )
    ap.add_argument("--ab", type=int, default=1, help="erste Laufnummer je Prüfstand (Standard 1)")
    ap.add_argument(
        "--laeufe", type=int, default=3, help="Zahl der Läufe je Prüfstand (Standard 3)"
    )
    ap.add_argument(
        "--fremd", action="store_true", help="zusätzlich eine Datei eines unbekannten Programms"
    )
    ap.add_argument("--ziel", type=Path, default=LANDING)
    a = ap.parse_args()

    # Der Startwert hängt an der Laufnummer: gleiche Eingabe, gleiche Dateien
    rng = np.random.default_rng(42 + a.ab)
    for v in versuchsplan(rng, a.ab, a.laeufe):
        ordner = a.ziel / v.pruefstand
        ordner.mkdir(parents=True, exist_ok=True)
        pfad = ordner / f"{v.versuch_id}.tdms"
        SCHREIBER[v.software](v, pfad, rng)
        print(f"{pfad}  ({v.software}, {pfad.stat().st_size / 1e6:.2f} MB)")
    if a.fremd:
        print(f"{schreibe_fremd(a.ziel, rng)}  (unbekanntes Programm)")


if __name__ == "__main__":
    main()
