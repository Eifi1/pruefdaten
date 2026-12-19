from pathlib import Path

import pytest

import pruefdaten_schnittstelle
from pruefdaten_schnittstelle.aufruf import aus_der_umgebung, eigene_ordner


def test_ohne_personen_startet_die_schnittstelle_nicht(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCHNITTSTELLE_ZUGAENGE", raising=False)

    with pytest.raises(SystemExit, match="SCHNITTSTELLE_ZUGAENGE"):
        aus_der_umgebung()


def test_beim_neuladen_werden_die_eigenen_pakete_beobachtet() -> None:
    ordner = eigene_ordner()

    assert str(Path(pruefdaten_schnittstelle.__file__).parent) in ordner
    assert all(Path(o).name.startswith("pruefdaten_") for o in ordner)
