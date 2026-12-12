"""Kleine Messdateien für die Tests der Plattform, geschrieben ohne den simulierten Prüfstand."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from nptdms import ChannelObject, RootObject, TdmsWriter

from messdatei import KOPF, Schreiber, messwerte


@pytest.fixture
def rigcontrol(tmp_path: Path) -> Schreiber:
    """Schreibt eine Datei in der Form von RigControl. Jede Angabe lässt sich verbiegen."""

    def schreibe(
        *,
        kopf: dict[str, Any] | None = None,
        ohne: frozenset[str] = frozenset(),
        einheiten: dict[str, str] | None = None,
        faktoren: dict[str, float] | None = None,
        gekuerzt: frozenset[str] = frozenset(),
    ) -> Path:
        namen = {
            "zeit": ("Zeit_s", None),
            "kraft_soll": ("Kraft_Soll_N", "N"),
            "kraft_ist": ("Kraft_Ist_N", "N"),
            "weg": ("Weg_mm", "mm"),
            "geschwindigkeit": ("Geschw_mm_s", "mm/s"),
            "temperatur": ("Temp_C", "°C"),
        }
        kanaele = []
        for signal, werte in messwerte().items():
            if signal in ohne:
                continue
            name, einheit = namen[signal]
            einheit = (einheiten or {}).get(signal, einheit)
            werte = werte * (faktoren or {}).get(signal, 1.0)
            if signal in gekuerzt:
                werte = werte[:-10]
            kanaele.append(
                ChannelObject(
                    "Messung", name, werte, properties={"Einheit": einheit} if einheit else {}
                )
            )
        pfad = tmp_path / "rigcontrol.tdms"
        with TdmsWriter(pfad) as schreiber:
            schreiber.write_segment(
                [RootObject(properties=KOPF if kopf is None else kopf), *kanaele]
            )
        return pfad

    return schreibe


@pytest.fixture
def testsuite(tmp_path: Path) -> Path:
    """Eine Datei in der Form von TestSuite: Zeitachse als Eigenschaft, float32, 500 Hz."""
    werte = messwerte(abtastrate_hz=500.0)
    zeitachse = {
        "wf_start_time": np.datetime64("2026-03-04T08:01:00"),
        "wf_start_offset": 0.0,
        "wf_increment": 1 / 500.0,
    }
    namen = {
        "kraft_soll": ("Force_Cmd", "N"),
        "kraft_ist": ("Force", "N"),
        "weg": ("Displacement", "mm"),
        "geschwindigkeit": ("Velocity", "mm/s"),
        "temperatur": ("Temperature", "degC"),
    }
    pfad = tmp_path / "testsuite.tdms"
    with TdmsWriter(pfad) as schreiber:
        schreiber.write_segment(
            [
                RootObject(properties={"rig": "P2", "test_id": "P2-V001", "block": 7}),
                *[
                    ChannelObject(
                        "Data",
                        name,
                        werte[signal].astype(np.float32),
                        properties={"unit_string": einheit, **zeitachse},
                    )
                    for signal, (name, einheit) in namen.items()
                ],
            ]
        )
    return pfad
