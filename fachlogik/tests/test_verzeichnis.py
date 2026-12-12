import numpy as np

from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KENNWERTARTEN,
    KLASSIERUNGEN,
    NACH_SIGNAL,
    REGELKREISE,
)


def test_je_messgroesse_gilt_eine_einheit() -> None:
    einheiten: dict[str, set[str]] = {}
    for kanal in KANAELE:
        einheiten.setdefault(kanal.messgroesse, set()).add(kanal.einheit)

    assert all(len(e) == 1 for e in einheiten.values())
    assert len(NACH_SIGNAL) == len(KANAELE)
    assert len({a.name for a in KENNWERTARTEN}) == len(KENNWERTARTEN)


def test_regelkreise_verbinden_soll_und_ist_derselben_messgroesse() -> None:
    for kreis in REGELKREISE:
        soll, ist = NACH_SIGNAL[kreis.soll_signal], NACH_SIGNAL[kreis.ist_signal]

        assert (soll.rolle, ist.rolle) == ("soll", "ist")
        assert soll.messgroesse == ist.messgroesse
        assert kreis.einheit == ist.einheit


def test_klassen_liegen_mittig_auf_runden_werten() -> None:
    for k in KLASSIERUNGEN:
        breite, mittel = k.grenzen_schwingbreite, k.grenzen_mittelwert

        assert np.allclose(np.diff(breite), k.klassenbreite)
        assert np.allclose(np.diff(mittel), k.klassenbreite)
        assert breite[0] == k.klassenbreite / 2  # die erste Klasse liegt um eine Klassenbreite
        assert breite[-1] >= k.groesste_schwingbreite
        assert np.allclose(mittel, -mittel[::-1])  # symmetrisch um null
        assert len(mittel) % 2 == 0  # null liegt in der Mitte einer Klasse
        assert k.hysterese == k.klassenbreite
        assert k.einheit in {
            kanal.einheit for kanal in KANAELE if kanal.messgroesse == k.messgroesse
        }


def test_version_hat_drei_stellen() -> None:
    assert [teil.isdigit() for teil in VERSION.split(".")] == [True, True, True]
