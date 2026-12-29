"""FE-Rechnungen ohne Datenbank und ohne Solver: Modell und Mitlesen."""

from pathlib import Path

import pytest

from pruefdaten_plattform.fe.ergebnis import Ergebnisleser, vergleichsspannung
from pruefdaten_plattform.fe.mitlesen import (
    Fortschritt,
    Inkrement,
    Iteration,
    Mitleser,
    Ort,
    fehlermeldung,
    inkrement,
    iteration,
)
from pruefdaten_plattform.fe.modell import (
    LAENGE_MM,
    NETZE,
    Eingaben,
    eingabedatei,
    lage,
    modellzeit_gesamt,
    oben,
    vorderseite,
)
from pruefdaten_plattform.fe.rechnen import NICHTS
from pruefdaten_plattform.fe.solver import Lokal, Slurm, aus_der_umgebung

# Aus einer Rechnung mit CalculiX 2.17
STA = """SUMMARY OF JOB INFORMATION
  STEP      INC     ATT  ITRS     TOT TIME     STEP TIME      INC TIME
     1          1     1     2  0.100000E+00  0.100000E+00  0.100000E+00
     1          2     1U    4  0.100000E+00  0.100000E+00  0.100000E+00
"""
CVG = """SUMMARY OF C0NVERGENCE INFORMATION
  STEP   INC  ATT   ITER     CONT.   RESID.        CORR.      RESID.      CORR.
                              EL.    FORCE         DISP       FLUX        TEMP.
                              (#)     (%)           (%)        (%)         (%)
     1     2     1     4        0  0.1655E+04  0.6223E+02  0.0000E+00  0.0000E+00
"""
AUSGABE = """CalculiX Version 2.17, Copyright(C) 1998-2020 Guido Dhondt
 average force= 197.127807
 largest residual force= 2313.134041 in node 544 and dof 3
 largest correction to disp= 6.683991e-02 in node 213 and dof 3
"""


def test_liest_iterationen_und_ueberspringt_den_kopf() -> None:
    assert [iteration(z) for z in CVG.splitlines()] == [
        None,
        None,
        None,
        None,
        Iteration(1, 2, 1, 4, 0, 1655.0, 62.23),
    ]


def test_ein_verworfener_versuch_ist_nicht_konvergiert() -> None:
    assert [i for z in STA.splitlines() if (i := inkrement(z))] == [
        Inkrement(1, 1, 1, True, 2, 0.1, 0.1, 0.1),
        Inkrement(1, 2, 1, False, 4, 0.1, 0.1, 0.1),
    ]


def test_passt_eine_zahl_nicht_in_die_spalte_fehlt_nur_sie() -> None:
    gelesen = iteration(
        "     1     2     1     4        0  **********  0.6223E+02  0.0E+00  0.0E+00"
    )

    assert gelesen == Iteration(1, 2, 1, 4, 0, None, 62.23)


def test_eine_halbe_zeile_wartet_auf_ihren_rest(tmp_path: Path) -> None:
    datei = tmp_path / "modell.sta"
    leser = Mitleser(datei)
    assert leser.neue() == []  # die Datei gibt es noch nicht

    datei.write_text("eins\nzw")
    assert leser.neue() == ["eins"]
    assert leser.neue() == []
    with datei.open("a") as weiter:
        weiter.write("ei\ndrei\n")
    assert leser.neue() == ["zwei", "drei"]


def test_fortschritt_gibt_jede_zeile_einmal(tmp_path: Path) -> None:
    (tmp_path / "modell.sta").write_text(STA)
    (tmp_path / "modell.cvg").write_text(CVG)
    (tmp_path / "ausgabe.txt").write_text(AUSGABE)
    fortschritt = Fortschritt(tmp_path, "grob")

    neues = fortschritt.neues()
    assert (len(neues.iterationen), len(neues.inkremente)) == (1, 2)
    assert neues.orte == [Ort(544, 3)]
    assert neues.version == "2.17"
    assert fortschritt.neues() == NICHTS


def test_nennt_den_fehler_des_solvers() -> None:
    ausgabe = """
 the increment is reattempted


 *ERROR: increment size smaller than minimum
 best solution and residuals are in the frd file

"""
    assert fehlermeldung(ausgabe) == "*ERROR: increment size smaller than minimum"
    assert fehlermeldung(" Job finished\n") is None


def test_modell_hat_je_weg_einen_schritt() -> None:
    einer = eingabedatei(Eingaben(0.6, None, "grob", 1e-5))
    zwei = eingabedatei(Eingaben(0.6, -0.3, "grob", 1e-5))

    assert (einer.count("*STEP"), zwei.count("*STEP")) == (1, 2)
    assert "OBEN,3,3,-0.3" in zwei
    assert (modellzeit_gesamt(None), modellzeit_gesamt(-0.3)) == (1.0, 2.0)


def test_netz_hat_alle_elemente_und_knoten() -> None:
    for netz, (breit, lang) in NETZE.items():
        teile = eingabedatei(Eingaben(0.6, None, netz, 1e-5)).split("*")
        knoten = next(t for t in teile if t.startswith("NODE,NSET")).splitlines()[1:]
        elemente = next(t for t in teile if t.startswith("ELEMENT")).splitlines()[1:]
        assert len(knoten) == (breit + 1) ** 2 * (lang + 1)
        assert len(elemente) == breit**2 * lang
        gebraucht = {n for e in elemente for n in e.split(",")[1:]}
        assert gebraucht == {k.split(",")[0] for k in knoten}


def test_vergleichsspannung_nach_von_mises() -> None:
    assert vergleichsspannung([0, 0, 300, 0, 0, 0]) == pytest.approx(300)
    assert vergleichsspannung([200, 200, 200, 0, 0, 0]) == 0  # allseitiger Druck verformt nicht
    assert vergleichsspannung([0, 0, 0, 100, 0, 0]) == pytest.approx(173.205, abs=1e-3)


def test_vorderseite_und_oberes_ende() -> None:
    assert {lage("grob", n)[2] for n in oben("grob")} == {LAENGE_MM}
    seite = [lage("grob", n) for n in vorderseite("grob")]
    assert len(seite) == 3 * 13
    assert all(y == min(b for _, b, c in seite if c == z) for _, y, z in seite)
    assert [x for x, _, _ in seite[:3]] == [-5, 0, 5]


def _block(name: str, werte: list[float]) -> list[str]:
    zeile = "".join(f"{w:12.5E}" for w in werte)
    knoten = 9 * 13  # das grobe Netz
    return [f" -4  {name:<11}4    1", *(f" -1{n:10d}{zeile}" for n in range(1, knoten + 1)), " -3"]


def test_ein_zustand_ist_erst_mit_allen_groessen_fertig() -> None:
    leser = Ergebnisleser("grob")
    verschiebung = _block("DISP", [0.0, 0.0, -0.5])
    kraft = _block("FORC", [0.0, 0.0, -100.0])

    # So endet die Datei, wenn der Solver aufgibt: Dieser Versuch zählt nicht
    assert list(leser.lies([*verschiebung, *kraft])) == []
    assert list(leser.lies([*verschiebung, *_block("STRESS", [0, 0, 300, 0, 0, 0]), *kraft])) == []
    (z,) = leser.lies([*_block("PE", [0.02]), *_block("ERROR", [1.0])])

    assert [z.kraft_n, z.weg_mm] == pytest.approx([-900, -0.5])
    assert [z.spannung_mpa, z.dehnung_prozent] == pytest.approx([300, 2])
    assert len(z.vorderseite) == 3 * 13


def test_der_ordner_fuer_slurm_entscheidet_wo_gerechnet_wird(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("FE_SOLVER", "FE_SLURM_ORDNER", "FE_SLURM_OPTIONEN"):
        monkeypatch.delenv(name, raising=False)
    assert aus_der_umgebung() == Lokal("ccx")

    monkeypatch.setenv("FE_SOLVER", "/opt/ccx")
    monkeypatch.setenv("FE_SLURM_ORDNER", "/gemeinsam")
    monkeypatch.setenv("FE_SLURM_OPTIONEN", "--partition=lang --account='mein labor'")
    assert aus_der_umgebung() == Slurm(
        Path("/gemeinsam"), "/opt/ccx", ("--partition=lang", "--account=mein labor")
    )
