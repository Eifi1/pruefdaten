import numpy as np
import pytest

from pruefdaten_plattform.einheiten import rechne_um
from pruefdaten_plattform.vorschau import HOECHSTENS, huellkurve


def test_huellkurve_behaelt_jede_spitze() -> None:
    werte = np.zeros(100_000)
    werte[54_321] = 9.5
    werte[12_345] = -7.0

    unten, oben, je_abschnitt = huellkurve(werte)

    assert len(unten) == len(oben) == HOECHSTENS
    assert je_abschnitt == 50
    assert oben.max() == 9.5
    assert unten.min() == -7.0
    assert int(oben.argmax()) == 54_321 // 50  # die Spitze liegt im richtigen Abschnitt


def test_huellkurve_umschliesst_das_signal() -> None:
    werte = np.random.default_rng(1).normal(size=12_345)

    unten, oben, je_abschnitt = huellkurve(werte)

    assert len(unten) <= HOECHSTENS
    for i, wert in enumerate(werte):
        assert unten[i // je_abschnitt] <= wert <= oben[i // je_abschnitt]


def test_kurzes_signal_bleibt_wie_es_ist() -> None:
    werte = np.array([3.0, 1.0, 2.0])

    unten, oben, je_abschnitt = huellkurve(werte)

    assert je_abschnitt == 1
    assert unten.tolist() == oben.tolist() == [3.0, 1.0, 2.0]


def test_umrechnung_mit_versatz() -> None:
    assert rechne_um(np.array([273.15, 300.0]), "Temperatur", "K") == pytest.approx([0.0, 26.85])
    assert rechne_um(np.array([1.5]), "Weg", "m") == pytest.approx([1500.0])


def test_unbekannte_einheit() -> None:
    with pytest.raises(ValueError, match="«bar» ist für Kraft nicht bekannt"):
        rechne_um(np.array([1.0]), "Kraft", "bar")
