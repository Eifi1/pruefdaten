import hashlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from nptdms import TdmsFile

from pruefdaten_simulation.generator import STOERFAELLE, dauerlaeufe, main, zufall
from pruefdaten_simulation.modell import Dauerlauf, signale
from pruefdaten_simulation.schreiber import FORMEN, VORLAEUFIG, schreibe_fremd, schreibe_lastzyklus

P1, P2, P3, P5 = dauerlaeufe(gesamt=20)


def pruefsumme(pfad: Path) -> str:
    return hashlib.sha256(pfad.read_bytes()).hexdigest()


@pytest.mark.parametrize("d", [P1, P2, P3, P5], ids=lambda d: d.programm)
def test_jedes_messprogramm_schreibt_seine_kanaele(d: Dauerlauf, tmp_path: Path) -> None:
    form = FORMEN[d.programm]
    pfad = schreibe_lastzyklus(d, 1, tmp_path, zufall(1, d, 1))

    with TdmsFile.open(pfad) as datei:
        gruppe = datei[form.gruppe]
        assert [k.name for k in gruppe.channels()] == list(form.kanaele.values())
        for kanal in gruppe.channels():
            assert len(kanal) == d.dauer_s * form.abtastrate_hz
        assert datei.properties[form.stammdaten["pruefstand"]] == d.pruefstand
        assert datei.properties[form.stammdaten["auftrag"]] == d.auftrag
        assert datei.properties[form.stammdaten["lastzyklus"]] == 1


def test_waehrend_des_schreibens_gibt_es_nur_die_vorlaeufige_datei(tmp_path: Path) -> None:
    ziel = tmp_path / "P1-V001_0001.tdms"
    vorlaeufig = tmp_path / ("P1-V001_0001.tdms" + VORLAEUFIG)
    groessen: list[int] = []

    def pause() -> None:
        assert not ziel.exists()
        groessen.append(vorlaeufig.stat().st_size)

    pfad = schreibe_lastzyklus(P1, 1, tmp_path, zufall(1, P1, 1), pause=pause)

    assert pfad == ziel
    assert not vorlaeufig.exists()
    assert groessen == sorted(groessen)
    assert len(set(groessen)) == 3  # die Datei ist zwischen den Stücken gewachsen


def test_abbruch_laesst_die_vorlaeufige_datei_liegen(tmp_path: Path) -> None:
    pfad = schreibe_lastzyklus(P1, 6, tmp_path, zufall(1, P1, 6), abbruch_nach=2)

    assert pfad.name.endswith(VORLAEUFIG)
    assert pfad.exists()
    assert not (tmp_path / "P1-V001_0006.tdms").exists()
    with TdmsFile.open(pfad) as datei:
        assert len(datei["Messung"]["Kraft_Ist_N"]) == P1.dauer_s * 1000 / 2


def test_gleiche_eingabe_ergibt_dieselbe_datei(tmp_path: Path) -> None:
    eins = schreibe_lastzyklus(P3, 1, tmp_path / "a", zufall(1, P3, 1))
    zwei = schreibe_lastzyklus(P3, 1, tmp_path / "b", zufall(1, P3, 1))
    andere = schreibe_lastzyklus(P3, 1, tmp_path / "c", zufall(1, P3, 1, variante=1))

    assert pruefsumme(eins) == pruefsumme(zwei)
    assert pruefsumme(eins) != pruefsumme(andere)


def test_fehlender_aufnehmer_fehlt_als_kanal(tmp_path: Path) -> None:
    pfad = schreibe_lastzyklus(P3, 6, tmp_path, zufall(1, P3, 6), ohne=frozenset({"temperatur"}))

    with TdmsFile.open(pfad) as datei:
        assert "T" not in [k.name for k in datei["raw"].channels()]
        assert "F" in [k.name for k in datei["raw"].channels()]


def test_zeit_als_eigenschaft_des_kanals(tmp_path: Path) -> None:
    pfad = schreibe_lastzyklus(P2, 2, tmp_path, zufall(1, P2, 2))

    with TdmsFile.open(pfad) as datei:
        kraft = datei["Data"]["Force"]
        assert kraft.properties["wf_increment"] == pytest.approx(1 / 500)
        assert kraft.properties["wf_start_time"] == np.datetime64(datetime(2026, 3, 4, 8, 0, 30))
        assert kraft.dtype == np.float32


def test_fremdes_messprogramm(tmp_path: Path) -> None:
    pfad = schreibe_fremd(tmp_path / "P4", np.random.default_rng(1))

    with TdmsFile.open(pfad) as datei:
        assert [g.name for g in datei.groups()] == ["Log"]


def test_der_pruefling_altert_ueber_den_dauerlauf() -> None:
    erster = signale(P1, 1, 1000, zufall(1, P1, 1))
    letzter = signale(P1, 20, 1000, zufall(1, P1, 20))

    assert np.ptp(letzter.weg) > 1.2 * np.ptp(erster.weg)  # weicher und mehr Spiel
    assert letzter.temperatur.mean() > erster.temperatur.mean() + 10
    assert np.ptp(letzter.kraft_ist) == pytest.approx(np.ptp(erster.kraft_ist), rel=0.02)


def test_ist_folgt_soll_mit_kleiner_abweichung() -> None:
    s = signale(P1, 1, 1000, zufall(1, P1, 1))
    abweichung = float(np.sqrt(np.mean((s.kraft_ist - s.kraft_soll) ** 2)))

    assert 0 < abweichung < 0.05 * P1.lastamplitude_n


def test_geschwindigkeit_ist_die_ableitung_des_wegs() -> None:
    s = signale(P1, 1, 1000, zufall(1, P1, 1))
    zurueckgelegt = np.cumsum(s.geschwindigkeit) / 1000

    # Der aufsummierte Weg folgt dem gemessenen bis auf Rauschen und den Anfangswert
    assert np.corrcoef(zurueckgelegt, s.weg)[0, 1] > 0.99


def test_schwingspiele_zaehlen_ueber_den_dauerlauf_weiter() -> None:
    erster = signale(P3, 1, 2000, zufall(1, P3, 1))
    zweiter = signale(P3, 2, 2000, zufall(1, P3, 2))

    assert erster.schwingspiel[0] == 0
    assert erster.schwingspiel[-1] == 39
    assert zweiter.schwingspiel[0] == 40


def test_aufruf_mit_allen_stoerfaellen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    aufruf = ["daten-erzeugen", "--ziel", str(tmp_path), "--bis", "2"]
    for name in STOERFAELLE:
        aufruf += ["--stoerfall", name]
    monkeypatch.setattr("sys.argv", aufruf)
    main()
    vorher = pruefsumme(tmp_path / "P1" / "P1-V001_0001.tdms")
    nachgeliefert = pruefsumme(tmp_path / "P2" / "P2-V001_0001.tdms")

    dateien = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file())
    assert dateien == [
        "P1/P1-V001_0001.tdms",
        "P1/P1-V001_0002.tdms",
        "P1/P1-V001_0003.tdms.tmp",
        "P2/P2-V001_0001.tdms",
        "P2/P2-V001_0002.tdms",
        "P3/P3-V001_0001.tdms",
        "P3/P3-V001_0002.tdms",
        "P3/P3-V001_0003.tdms",
        "P4/log_0001.tdms",
        "P5/P5-V001_0001.tdms",
        "P5/P5-V001_0002.tdms",
    ]

    # Ohne Störfall noch einmal: P1 bleibt gleich, bei P2 liegt wieder die erste Lieferung
    monkeypatch.setattr("sys.argv", aufruf[:5])
    main()
    assert pruefsumme(tmp_path / "P1" / "P1-V001_0001.tdms") == vorher
    assert pruefsumme(tmp_path / "P2" / "P2-V001_0001.tdms") != nachgeliefert
