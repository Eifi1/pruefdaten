"""Schreibt einen Lastzyklus so, wie ein Messrechner es tut.

Die Datei wächst unter einem vorläufigen Namen (.tmp) und wird am Ende umbenannt. Das
Umbenennen ist das Zeichen «fertig». Bricht der Lauf ab, bleibt die .tmp-Datei liegen.

Drei erfundene Messprogramme schreiben dieselbe Messung in drei Formen, ein viertes eine
Messung mit mehreren Regelkreisen:

  RigControl  Gruppe "Messung", deutsche Kanalnamen, eigener Zeitkanal, float64, 1000 Hz
  TestSuite   Gruppe "Data", englische Kanalnamen, Zeit als Eigenschaft des Kanals
              (wf_start_time, wf_increment), float32, 500 Hz
  DuraLab     Gruppe "raw", Kurznamen, eigener Zeitkanal, Zähler der Schwingspiele,
              keine Geschwindigkeit, 2000 Hz
  AxisLab     Gruppe "Bench", Namen mit Set und Act, Weg, Drehmoment, Druck, Temperatur und
              Feuchte geregelt, Kraft nur gemessen, in kN und MPa, 500 Hz
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from nptdms import ChannelObject, RootObject, TdmsWriter

from pruefdaten_simulation.mehrgroessen import mehrgroessen
from pruefdaten_simulation.modell import Dauerlauf, Feld, signale

SEGMENTE = 4
VORLAEUFIG = ".tmp"


@dataclass(frozen=True)
class Form:
    """Wie ein Messprogramm die Messung in die Datei schreibt."""

    gruppe: str
    abtastrate_hz: int
    kanaele: dict[str, str]  # Signal -> Kanalname in der Datei
    stammdaten: dict[str, str]  # einheitlicher Name -> Eigenschaft im Dateikopf
    typ: type[np.floating[Any]] = np.float64
    zeit_als_eigenschaft: bool = False
    einheit: str | None = None  # Name der Eigenschaft, in der die Einheit steht
    einheiten: dict[str, str] = field(default_factory=dict)
    # Signal -> Faktor, wenn das Programm in einer anderen Einheit schreibt
    faktoren: dict[str, float] = field(default_factory=dict)
    mehrere_regelkreise: bool = False


FORMEN = {
    "RigControl": Form(
        gruppe="Messung",
        abtastrate_hz=1000,
        kanaele={
            "zeit": "Zeit_s",
            "kraft_soll": "Kraft_Soll_N",
            "kraft_ist": "Kraft_Ist_N",
            "weg": "Weg_mm",
            "geschwindigkeit": "Geschw_mm_s",
            "temperatur": "Temp_C",
        },
        stammdaten={
            "pruefstand": "Pruefstand",
            "auftrag": "Auftrag",
            "projekt": "Projekt",
            "versuch": "Versuch",
            "pruefling": "Pruefling",
            "lastzyklus": "Lastzyklus",
            "lastzyklen_geplant": "Lastzyklen_geplant",
            "startzeit": "Startzeit",
        },
        einheit="Einheit",
        einheiten={
            "kraft_soll": "N",
            "kraft_ist": "N",
            "weg": "mm",
            "geschwindigkeit": "mm/s",
            "temperatur": "°C",
        },
    ),
    "TestSuite": Form(
        gruppe="Data",
        abtastrate_hz=500,
        kanaele={
            "kraft_soll": "Force_Cmd",
            "kraft_ist": "Force",
            "weg": "Displacement",
            "geschwindigkeit": "Velocity",
            "temperatur": "Temperature",
        },
        stammdaten={
            "pruefstand": "rig",
            "auftrag": "order",
            "projekt": "project",
            "versuch": "test_id",
            "pruefling": "specimen",
            "lastzyklus": "block",
            "lastzyklen_geplant": "blocks_planned",
        },
        typ=np.float32,
        zeit_als_eigenschaft=True,
        einheit="unit_string",
        einheiten={
            "kraft_soll": "N",
            "kraft_ist": "N",
            "weg": "mm",
            "geschwindigkeit": "mm/s",
            "temperatur": "degC",
        },
    ),
    "DuraLab": Form(
        gruppe="raw",
        abtastrate_hz=2000,
        kanaele={
            "zeit": "t",
            "kraft_soll": "F_set",
            "kraft_ist": "F",
            "weg": "s",
            "temperatur": "T",
            "schwingspiel": "cycle",
        },
        stammdaten={
            "pruefstand": "Station",
            "auftrag": "Job",
            "projekt": "Project",
            "versuch": "Run",
            "pruefling": "Part",
            "lastzyklus": "Seq",
            "lastzyklen_geplant": "SeqTotal",
            "startzeit": "Started",
        },
    ),
    "AxisLab": Form(
        gruppe="Bench",
        abtastrate_hz=500,
        kanaele={
            "zeit": "Time",
            "weg_soll": "Stroke.Set",
            "weg": "Stroke.Act",
            "kraft_ist": "Force.Act",
            "drehmoment_soll": "Torque.Set",
            "drehmoment_ist": "Torque.Act",
            "druck_soll": "Press.Set",
            "druck_ist": "Press.Act",
            "temperatur_soll": "Temp.Set",
            "temperatur": "Temp.Act",
            "feuchte_soll": "Humid.Set",
            "feuchte_ist": "Humid.Act",
        },
        stammdaten={
            "pruefstand": "Bench",
            "auftrag": "Order",
            "projekt": "Project",
            "versuch": "Test",
            "pruefling": "Specimen",
            "lastzyklus": "Cycle",
            "lastzyklen_geplant": "CyclesPlanned",
            "startzeit": "Start",
        },
        einheit="Unit",
        einheiten={
            "weg_soll": "mm",
            "weg": "mm",
            "kraft_ist": "kN",
            "drehmoment_soll": "N·m",
            "drehmoment_ist": "N·m",
            "druck_soll": "MPa",
            "druck_ist": "MPa",
            "temperatur_soll": "degC",
            "temperatur": "degC",
            "feuchte_soll": "%RH",
            "feuchte_ist": "%RH",
        },
        faktoren={"kraft_ist": 0.001, "druck_soll": 0.1, "druck_ist": 0.1},
        mehrere_regelkreise=True,
    ),
}


def dateiname(d: Dauerlauf, nr: int) -> str:
    return f"{d.versuch}_{nr:04d}.tdms"


def _kopf(form: Form, d: Dauerlauf, nr: int) -> RootObject:
    werte: dict[str, str | int] = {
        "pruefstand": d.pruefstand,
        "auftrag": d.auftrag,
        "projekt": d.projekt,
        "versuch": d.versuch,
        "pruefling": d.pruefling,
        "lastzyklus": nr,
        "lastzyklen_geplant": d.lastzyklen,
        "startzeit": d.beginn(nr).isoformat(),
    }
    return RootObject(
        properties={form.stammdaten[k]: v for k, v in werte.items() if k in form.stammdaten}
    )


def _kanaele(
    form: Form, d: Dauerlauf, nr: int, s: Mapping[str, Feld], teil: slice, ohne: frozenset[str]
) -> list[ChannelObject]:
    kanaele = []
    for signal, name in form.kanaele.items():
        if signal in ohne:
            continue
        werte: Any = s[signal][teil]
        if signal != "schwingspiel":
            werte = (werte * form.faktoren.get(signal, 1.0)).astype(form.typ)
        eigenschaften: dict[str, Any] = {}
        if form.einheit and signal in form.einheiten:
            eigenschaften[form.einheit] = form.einheiten[signal]
        if form.zeit_als_eigenschaft:
            eigenschaften["wf_start_time"] = np.datetime64(d.beginn(nr).replace(tzinfo=None))
            eigenschaften["wf_start_offset"] = 0.0
            eigenschaften["wf_increment"] = 1 / form.abtastrate_hz
        kanaele.append(ChannelObject(form.gruppe, name, werte, properties=eigenschaften))
    return kanaele


def schreibe_lastzyklus(
    d: Dauerlauf,
    nr: int,
    ordner: Path,
    rng: np.random.Generator,
    *,
    pause: Callable[[], None] = lambda: None,
    abbruch_nach: int | None = None,
    ohne: frozenset[str] = frozenset(),
    regelfehler: float = 0.0,
) -> Path:
    """Schreibt den Lastzyklus nr in SEGMENTE Stücken und benennt die Datei am Ende um.

    pause läuft zwischen zwei Stücken, in dieser Zeit ist die Datei unfertig sichtbar.
    abbruch_nach beendet den Lauf nach so vielen Stücken, die .tmp-Datei bleibt liegen.
    ohne lässt Signale weg, als wäre ein Aufnehmer nicht angeschlossen.
    regelfehler lässt den Regler schlechter folgen, siehe signale().
    """
    form = FORMEN[d.programm]
    s: Mapping[str, Feld] = (
        mehrgroessen(d, nr, form.abtastrate_hz, rng, regelfehler)
        if form.mehrere_regelkreise
        else vars(signale(d, nr, form.abtastrate_hz, rng, regelfehler))
    )
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / dateiname(d, nr)
    vorlaeufig = ziel.with_name(ziel.name + VORLAEUFIG)
    grenzen = np.linspace(0, len(s["zeit"]), SEGMENTE + 1).astype(int)
    with TdmsWriter(vorlaeufig) as schreiber:
        for i in range(SEGMENTE):
            if abbruch_nach is not None and i >= abbruch_nach:
                return vorlaeufig
            if i > 0:
                pause()
            teil = slice(int(grenzen[i]), int(grenzen[i + 1]))
            kopf = [_kopf(form, d, nr)] if i == 0 else []
            schreiber.write_segment([*kopf, *_kanaele(form, d, nr, s, teil, ohne)])
    vorlaeufig.replace(ziel)
    return ziel


def schreibe_fremd(ordner: Path, rng: np.random.Generator, nr: int = 1) -> Path:
    """Eine Datei eines Messprogramms, das keine Regel kennt. Sie gehört in die Quarantäne."""
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f"log_{nr:04d}.tdms"
    vorlaeufig = ziel.with_name(ziel.name + VORLAEUFIG)
    with TdmsWriter(vorlaeufig) as schreiber:
        schreiber.write_segment(
            [
                RootObject(properties={"bench": ordner.name}),
                ChannelObject("Log", "load", rng.normal(0, 1, 1000)),
                ChannelObject("Log", "stroke", rng.normal(0, 1, 1000)),
            ]
        )
    vorlaeufig.replace(ziel)
    return ziel
