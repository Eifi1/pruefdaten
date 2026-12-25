import numpy as np

from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KENNWERTARTEN,
    KENNWERTNAMEN,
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


def test_namen_fuer_menschen_sind_eindeutig_und_beginnen_gross() -> None:
    kanalnamen = [k.bezeichnung for k in KANAELE]

    assert len(set(kanalnamen)) == len(kanalnamen)
    assert NACH_SIGNAL["kraft_soll"].bezeichnung == "Kraft Soll"
    assert NACH_SIGNAL["weg"].bezeichnung == "Weg Ist"
    assert all(n[0].isupper() for n in [*kanalnamen, *KENNWERTNAMEN.values()])
    assert {a.name for a in KENNWERTARTEN} <= KENNWERTNAMEN.keys()


def test_regelkreise_verbinden_soll_und_ist_derselben_messgroesse() -> None:
    for kreis in REGELKREISE:
        soll, ist = NACH_SIGNAL[kreis.soll_signal], NACH_SIGNAL[kreis.ist_signal]

        assert (soll.rolle, ist.rolle) == ("soll", "ist")
        assert soll.messgroesse == ist.messgroesse
        assert kreis.einheit == ist.einheit


def test_klassen_liegen_mittig_auf_runden_werten() -> None:
    for k in KLASSIERUNGEN:
        grenzen = k.grenzen
        mitten = (grenzen[:-1] + grenzen[1:]) / 2

        assert np.allclose(np.diff(grenzen), k.klassenbreite)
        assert np.allclose(grenzen, -grenzen[::-1])  # symmetrisch um null
        assert np.allclose(mitten / k.klassenbreite, np.round(mitten / k.klassenbreite))
        assert 0.0 in mitten  # null liegt in der Mitte einer Klasse
        assert grenzen[-1] > k.groesster_betrag
        assert k.hysterese == k.klassenbreite
        assert k.einheit in {
            kanal.einheit for kanal in KANAELE if kanal.messgroesse == k.messgroesse
        }


def test_version_hat_drei_stellen() -> None:
    assert [teil.isdigit() for teil in VERSION.split(".")] == [True, True, True]
