"""Mitlesen: die Regelgüte einer Datei, die noch geschrieben wird."""

import json
from pathlib import Path

import numpy as np
import pytest
from nptdms import ChannelObject, TdmsWriter

from messrechner import MORGEN, Messrechner
from pruefdaten_agent.mitlesen import Mitlesen

VORGABE = {
    "gruppe": "Messung",
    "regelkreise": [{"name": "kraft", "soll": "Kraft_Soll_N", "ist": "Kraft_Ist_N"}],
}


def signale(n: int, fehler: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    zeit = np.arange(n) / 1000
    soll = 6000 * np.sin(2 * np.pi * 2 * zeit)
    ist = (0.99 - fehler) * 6000 * np.sin(2 * np.pi * 2 * zeit - 0.03 - 3 * fehler)
    return soll, ist


def r2_und_anteil(soll: np.ndarray, ist: np.ndarray) -> tuple[float, float]:
    """So rechnet es die Fachlogik, auf allen Werten auf einmal."""
    r2 = 1 - np.sum((ist - soll) ** 2) / np.sum((soll - np.mean(soll)) ** 2)
    return float(r2), float(np.max(np.abs(ist - soll)) / ((soll.max() - soll.min()) / 2))


def test_stueckweise_gelesen_ergibt_dasselbe_wie_alles_auf_einmal(tmp_path: Path) -> None:
    pfad = tmp_path / "P1-V001_0001.tdms.tmp"
    soll, ist = signale(8000)
    mit = Mitlesen()
    gelesen = []
    with TdmsWriter(pfad) as schreiber:
        for teil in np.array_split(np.arange(8000), 4):
            schreiber.write_segment(
                [
                    ChannelObject("Messung", "Kraft_Soll_N", soll[teil]),
                    ChannelObject("Messung", "Kraft_Ist_N", ist[teil]),
                ]
            )
            schreiber._file.flush()  # was das Messprogramm geschrieben hat, liegt auf der Platte
            (kraft,) = mit.lies(pfad, VORGABE)
            gelesen.append(kraft["werte"])

    assert gelesen == [2000, 4000, 6000, 8000]  # jedes Mal nur das Neue dazu
    r2, anteil = r2_und_anteil(soll, ist)
    assert kraft["regelkreis"] == "kraft"
    assert kraft["r2"] == pytest.approx(r2, rel=1e-12)
    assert kraft["abweichung_anteil"] == pytest.approx(anteil, rel=1e-12)


def test_ein_fehlender_kanal_gibt_nichts_statt_eines_fehlers(tmp_path: Path) -> None:
    pfad = tmp_path / "fremd.tdms.tmp"
    with TdmsWriter(pfad) as schreiber:
        schreiber.write_segment([ChannelObject("Log", "load", np.ones(10))])

    assert Mitlesen().lies(pfad, VORGABE) == []


def test_eine_fertige_datei_wird_vergessen(tmp_path: Path) -> None:
    pfad = tmp_path / "a.tdms.tmp"
    soll, ist = signale(100)
    with TdmsWriter(pfad) as schreiber:
        schreiber.write_segment(
            [
                ChannelObject("Messung", "Kraft_Soll_N", soll),
                ChannelObject("Messung", "Kraft_Ist_N", ist),
            ]
        )
    mit = Mitlesen()
    mit.lies(pfad, VORGABE)

    mit.vergiss_ausser(set())

    assert mit._stand == {}


def test_das_lebenszeichen_traegt_die_regelguete_bis_jetzt(rechner: Messrechner) -> None:
    rechner.speicher.schreibe("vorgaben/P1.json", json.dumps(VORGABE).encode())
    soll, ist = signale(4000, fehler=0.1)
    pfad = rechner.ordner / "P1-V001_0007.tdms.tmp"
    with TdmsWriter(pfad) as schreiber:
        schreiber.write_segment(
            [
                ChannelObject("Messung", "Kraft_Soll_N", soll),
                ChannelObject("Messung", "Kraft_Ist_N", ist),
            ]
        )

    rechner.dienst.durchlauf(MORGEN)

    zeichen = json.loads(rechner.speicher.lies("lebenszeichen/P1.json") or b"{}")
    (kraft,) = zeichen["laufend"][0]["regelguete"]
    r2, anteil = r2_und_anteil(soll, ist)
    assert (kraft["regelkreis"], kraft["werte"]) == ("kraft", 4000)
    assert kraft["r2"] == pytest.approx(r2)
    assert kraft["abweichung_anteil"] == pytest.approx(anteil)


def test_ohne_vorgabe_kein_mitlesen(rechner: Messrechner) -> None:
    rechner.schreibe("P1-V001_0007.tdms.tmp", b"halb geschrieben")

    rechner.dienst.durchlauf(MORGEN)

    zeichen = json.loads(rechner.speicher.lies("lebenszeichen/P1.json") or b"{}")
    assert "regelguete" not in zeichen["laufend"][0]
