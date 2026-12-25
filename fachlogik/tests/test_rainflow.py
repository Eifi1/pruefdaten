"""Schwingspiele zählen. Das Beispiel stammt aus ASTM E1049-85."""

from collections import Counter

import numpy as np
import pytest
import rainflow as vergleichspaket

from pruefdaten_fachlogik import Feld
from pruefdaten_fachlogik.rainflow import (
    kollektiv,
    mittelwert,
    schwingbreite,
    schwingspiele,
    umkehrpunkte,
    vier_punkt,
)
from pruefdaten_fachlogik.verzeichnis import KLASSIERUNG_NACH_MESSGROESSE

ASTM = [-2.0, 1.0, -3.0, 5.0, -1.0, 3.0, -4.0, 4.0, -2.0]
KRAFT = KLASSIERUNG_NACH_MESSGROESSE["Kraft"]


def sinus(amplitude: float, frequenz_hz: float = 2.0, dauer_s: float = 20.0) -> Feld:
    zeit = np.arange(int(dauer_s * 1000)) / 1000
    return amplitude * np.sin(2 * np.pi * frequenz_hz * zeit)


def als_menge(spiele: Feld) -> Counter[tuple[float, float]]:
    """Schwingbreite und Mittelwert je Schwingspiel, ohne die Richtung."""
    paare = zip(schwingbreite(spiele), mittelwert(spiele), strict=True)
    return Counter((round(float(b), 9), round(float(m), 9)) for b, m in paare)


def mit_richtung(spiele: Feld) -> Counter[tuple[float, float]]:
    return Counter((round(float(von), 9), round(float(nach), 9)) for von, nach in spiele)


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


def test_die_richtung_bleibt_erhalten() -> None:
    steigend = np.array([0.0, 10.0, 4.0, 7.0, 0.0, 10.0])  # kleine Schleife von 4 nach 7
    fallend = np.array([10.0, 0.0, 7.0, 4.0, 10.0, 0.0])  # kleine Schleife von 7 nach 4

    # Erst schliesst die kleine Schleife, danach die grosse, die sie umgibt
    assert vier_punkt(list(steigend))[0] == [(4.0, 7.0), (10.0, 0.0)]
    assert vier_punkt(list(fallend))[0] == [(7.0, 4.0), (0.0, 10.0)]


@pytest.mark.parametrize("startwert", range(4))
def test_im_wiederholten_block_haben_innere_schwingspiele_dieselbe_richtung(startwert: int) -> None:
    """Nur beim äussersten Schwingspiel hängt die Richtung davon ab, wo der Block beginnt."""
    block = np.random.default_rng(200 + startwert).normal(0, 1, 300).cumsum()
    einmal = mit_richtung(schwingspiele(block, hysterese=0.0))
    zweimal = mit_richtung(schwingspiele(np.concatenate([block, block]), hysterese=0.0))
    groesste = max(abs(nach - von) for von, nach in einmal)

    def innere(menge: Counter[tuple[float, float]]) -> Counter[tuple[float, float]]:
        return Counter({s: n for s, n in menge.items() if abs(s[1] - s[0]) < groesste})

    assert innere(zweimal) == Counter({s: 2 * n for s, n in innere(einmal).items()})


def test_sinus_hat_ein_schwingspiel_je_periode() -> None:
    spiele = schwingspiele(sinus(6000.0), KRAFT.hysterese)

    assert len(spiele) == 40
    assert schwingbreite(spiele) == pytest.approx(12_000.0)
    assert mittelwert(spiele) == pytest.approx(0.0, abs=1e-6)


def test_rauschen_erzeugt_keine_zusaetzlichen_schwingspiele() -> None:
    verrauscht = sinus(6000.0) + np.random.default_rng(1).normal(0, 60.0, 20_000)

    assert len(schwingspiele(verrauscht, KRAFT.hysterese)) == 40
    assert len(schwingspiele(verrauscht, hysterese=0.0)) > 1000


def test_konstantes_signal_hat_keine_schwingspiele() -> None:
    assert len(schwingspiele(np.full(1000, 5.0), KRAFT.hysterese)) == 0
    assert len(schwingspiele(np.array([]), KRAFT.hysterese)) == 0


def klasse(wert: float) -> int:
    return int(np.searchsorted(KRAFT.grenzen, wert)) - 1


def test_kollektiv_klassiert_von_und_nach() -> None:
    signal = np.concatenate([sinus(6000.0, dauer_s=5.0), 2000.0 + sinus(2000.0, 8.0, 5.0)])
    k = kollektiv(schwingspiele(signal, KRAFT.hysterese), KRAFT.grenzen)

    belegt = {(int(i), int(j)): int(k.anzahl[i, j]) for i, j in np.argwhere(k.anzahl)}
    # Zehn grosse Schwingspiele zwischen -6000 und 6000, vierzig kleine zwischen 0 und 4000
    grosse = belegt.get((klasse(-6000.0), klasse(6000.0)), 0) + belegt.get(
        (klasse(6000.0), klasse(-6000.0)), 0
    )
    kleine = belegt.get((klasse(0.0), klasse(4000.0)), 0) + belegt.get(
        (klasse(4000.0), klasse(0.0)), 0
    )
    assert grosse == 10
    assert kleine == 40
    assert k.ausserhalb == 0
    assert k.summe == sum(belegt.values())
    assert all(i != j for i, j in belegt)  # nichts auf der Diagonale


def test_schwingspiele_jenseits_der_klassen_werden_gemeldet() -> None:
    k = kollektiv(schwingspiele(sinus(12_000.0), KRAFT.hysterese), KRAFT.grenzen)

    assert int(k.anzahl.sum()) == 0
    assert k.ausserhalb == 40
    assert k.summe == 40


def test_bei_gleich_grossen_schwingspielen_entscheidet_das_rauschen_ueber_die_richtung() -> None:
    """Deshalb gibt es gefaltet(): beide Richtungen zusammen, unterer Wert vor oberem."""
    verrauscht = sinus(6000.0) + np.random.default_rng(1).normal(0, 60.0, 20_000)
    k = kollektiv(schwingspiele(verrauscht, KRAFT.hysterese), KRAFT.grenzen)
    unten, oben = klasse(-6000.0), klasse(6000.0)

    assert k.anzahl[unten, oben] > 0
    assert k.anzahl[oben, unten] > 0
    assert k.anzahl[unten, oben] + k.anzahl[oben, unten] == 40
    assert k.gefaltet()[unten, oben] == 40
    assert int(k.gefaltet().sum()) == 40


def test_beispiel_der_praesentation() -> None:
    """Steht so in oberflaeche/src/praesentation/Rainflow.tsx."""
    signal = np.array([0, 6, -2, 3, -6, 4]) * 1000.0
    assert schwingspiele(signal, 1000.0).tolist() == [[-2000, 3000], [4000, 0], [-6000, 6000]]
