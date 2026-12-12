"""Schwingspiele zählen. Das Beispiel stammt aus ASTM E1049-85."""

from collections import Counter

import numpy as np
import pytest
import rainflow as vergleichspaket

from pruefdaten_fachlogik import Feld
from pruefdaten_fachlogik.rainflow import kollektiv, schwingspiele, umkehrpunkte, vier_punkt
from pruefdaten_fachlogik.verzeichnis import KLASSIERUNG_NACH_MESSGROESSE

ASTM = [-2.0, 1.0, -3.0, 5.0, -1.0, 3.0, -4.0, 4.0, -2.0]
KRAFT = KLASSIERUNG_NACH_MESSGROESSE["Kraft"]


def sinus(amplitude: float, frequenz_hz: float = 2.0, dauer_s: float = 20.0) -> Feld:
    zeit = np.arange(int(dauer_s * 1000)) / 1000
    return amplitude * np.sin(2 * np.pi * frequenz_hz * zeit)


def als_menge(spiele: Feld) -> Counter[tuple[float, float]]:
    return Counter((round(float(b), 9), round(float(m), 9)) for b, m in spiele)


def test_umkehrpunkte() -> None:
    assert umkehrpunkte(np.array([0.0, 1.0, 2.0, 1.5, 3.0, -1.0, -1.0, 0.5])) == [
        0.0,
        2.0,
        1.5,
        3.0,
        -1.0,
        0.5,
    ]
    assert umkehrpunkte(np.array([])) == []
    assert umkehrpunkte(np.array([4.0, 4.0, 4.0])) == [4.0]


def test_hysterese_haelt_kleine_schwankungen_fern() -> None:
    signal = np.array([0.0, 10.0, 9.5, 10.5, 0.0, 0.4, -0.2, 10.0])

    assert umkehrpunkte(signal, hysterese=1.0) == [0.0, 10.5, -0.2, 10.0]


def test_vier_punkt_am_beispiel_der_norm() -> None:
    geschlossen, residuum = vier_punkt(ASTM)

    assert geschlossen == [(-1.0, 3.0)]
    assert residuum == [-2.0, 1.0, -3.0, 5.0, -4.0, 4.0, -2.0]


def test_mit_verdoppeltem_residuum_schliessen_alle_schwingspiele() -> None:
    """Das Ergebnis der Norm für eine Lastfolge, die sich wiederholt."""
    spiele = schwingspiele(np.array(ASTM), hysterese=0.0)

    assert als_menge(spiele) == Counter(
        {(3.0, -0.5): 1, (4.0, 1.0): 1, (7.0, 0.5): 1, (9.0, 0.5): 1}
    )


@pytest.mark.parametrize("startwert", range(8))
def test_gleiches_ergebnis_wie_das_paket_rainflow(startwert: int) -> None:
    """Gegenprobe mit dem verbreiteten Paket, das nach ASTM E1049-85 mit drei Punkten zählt.

    Für eine Lastfolge, die sich wiederholt, beginnt die Norm beim grössten Wert. Das Paket
    zählt dann alles als ganze Schwingspiele, nur das grösste als zwei halbe. Zusammen
    ergeben sie dasselbe wie das Vier-Punkt-Verfahren mit verdoppeltem Residuum.
    """
    signal = np.random.default_rng(startwert).normal(0, 1, 400).cumsum()
    punkte = umkehrpunkte(signal)
    hoechster = int(np.argmax(punkte))
    wiederholt = punkte[hoechster:] + punkte[: hoechster + 1]

    erwartet = Counter[tuple[float, float]]()
    halbe = 0
    for breite, mittel, anzahl, _, _ in vergleichspaket.extract_cycles(wiederholt):
        erwartet[round(breite, 9), round(mittel, 9)] += anzahl
        halbe += anzahl == 0.5

    assert halbe == 2  # hin und zurück über die grösste Schwingbreite
    assert als_menge(schwingspiele(signal, hysterese=0.0)) == erwartet


@pytest.mark.parametrize("startwert", range(4))
def test_ein_wiederholter_block_zaehlt_doppelt(startwert: int) -> None:
    """Deshalb lassen sich die Kollektive der Lastzyklen eines Dauerlaufs addieren."""
    block = np.random.default_rng(100 + startwert).normal(0, 1, 300).cumsum()
    einmal = als_menge(schwingspiele(block, hysterese=0.0))
    zweimal = als_menge(schwingspiele(np.concatenate([block, block]), hysterese=0.0))

    assert zweimal == Counter({spiel: 2 * anzahl for spiel, anzahl in einmal.items()})


def test_sinus_hat_ein_schwingspiel_je_periode() -> None:
    spiele = schwingspiele(sinus(6000.0), KRAFT.hysterese)

    assert len(spiele) == 40
    assert spiele[:, 0] == pytest.approx(12_000.0)
    assert spiele[:, 1] == pytest.approx(0.0, abs=1e-6)


def test_rauschen_erzeugt_keine_zusaetzlichen_schwingspiele() -> None:
    verrauscht = sinus(6000.0) + np.random.default_rng(1).normal(0, 60.0, 20_000)

    assert len(schwingspiele(verrauscht, KRAFT.hysterese)) == 40
    assert len(schwingspiele(verrauscht, hysterese=0.0)) > 1000


def test_konstantes_signal_hat_keine_schwingspiele() -> None:
    assert len(schwingspiele(np.full(1000, 5.0), KRAFT.hysterese)) == 0
    assert len(schwingspiele(np.array([]), KRAFT.hysterese)) == 0


def test_kollektiv_klassiert_nach_schwingbreite_und_mittelwert() -> None:
    signal = np.concatenate([sinus(6000.0, dauer_s=5.0), 2000.0 + sinus(1500.0, 8.0, 5.0)])
    k = kollektiv(
        schwingspiele(signal, KRAFT.hysterese),
        KRAFT.grenzen_schwingbreite,
        KRAFT.grenzen_mittelwert,
    )
    breite = KRAFT.grenzen_schwingbreite
    mittel = KRAFT.grenzen_mittelwert

    belegt = {(int(i), int(j)): int(k.anzahl[i, j]) for i, j in np.argwhere(k.anzahl)}
    gross = (int(np.searchsorted(breite, 12_000.0)) - 1, int(np.searchsorted(mittel, 0.0)) - 1)
    klein = (int(np.searchsorted(breite, 3000.0)) - 1, int(np.searchsorted(mittel, 2000.0)) - 1)
    assert belegt[gross] == 10
    assert belegt[klein] == 40
    assert k.ausserhalb == 0
    assert k.summe == sum(belegt.values())


def test_schwingspiele_jenseits_der_klassen_werden_gemeldet() -> None:
    k = kollektiv(
        schwingspiele(sinus(12_000.0), KRAFT.hysterese),
        KRAFT.grenzen_schwingbreite,
        KRAFT.grenzen_mittelwert,
    )

    assert int(k.anzahl.sum()) == 0
    assert k.ausserhalb == 40
    assert k.summe == 40
