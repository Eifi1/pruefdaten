"""Die bestätigten Kennwerte der Prüfdateien.

Schlägt dieser Test fehl, hat sich ein Ergebnis geändert. Dann braucht es eine neue
Version der Fachlogik und eine neue Bestätigung, nicht einen angepassten Test.
"""

import json
from pathlib import Path

import pytest

from pruefdaten_fachlogik import VERSION, pruefdateien
from pruefdaten_fachlogik.herkunft import quelltext
from pruefdaten_fachlogik.pruefdateien import ERWARTET, NichtBestaetigt, bestaetige, main, pruefe
from pruefdaten_fachlogik.rechnungen import MODULE

ORDNER = Path(__file__).parent / "pruefdateien"


def kopie(ziel: Path) -> Path:
    for pfad in ORDNER.iterdir():
        if pfad.suffix in {".npz", ".json"}:
            (ziel / pfad.name).write_bytes(pfad.read_bytes())
    return ziel


def test_pruefdateien_stimmen_mit_den_bestaetigten_kennwerten_ueberein() -> None:
    assert pruefe(ORDNER) == []


def test_es_gibt_pruefdateien_mit_und_ohne_geschwindigkeit() -> None:
    dateien = json.loads((ORDNER / ERWARTET).read_text(encoding="utf-8"))["dateien"]

    assert sorted(dateien) == [
        "alle_regelkreise",
        "feder_mit_daempfer",
        "ohne_geschwindigkeit",
        "zwei_laststufen",
    ]
    assert dateien["feder_mit_daempfer"]["datei"]["arbeit_j"] is not None
    assert dateien["ohne_geschwindigkeit"]["datei"]["arbeit_j"] is None
    assert "leistung" not in dateien["ohne_geschwindigkeit"]["grund"]


def test_ein_geaendertes_ergebnis_faellt_auf(tmp_path: Path) -> None:
    ordner = kopie(tmp_path)
    erwartet = json.loads((ordner / ERWARTET).read_text(encoding="utf-8"))
    erwartet["dateien"]["feder_mit_daempfer"]["grund"]["kraft_ist"]["maximum"] += 0.001
    del erwartet["dateien"]["zwei_laststufen"]["zusatz"]["kraft_ist/hauptfrequenz"]
    (ordner / ERWARTET).write_text(json.dumps(erwartet), encoding="utf-8")

    meldungen = pruefe(ordner)

    assert len(meldungen) == 2
    assert "/feder_mit_daempfer/grund/kraft_ist/maximum" in meldungen[0]
    assert "/zwei_laststufen/zusatz" in meldungen[1]


def test_eine_neue_version_braucht_eine_neue_bestaetigung(tmp_path: Path) -> None:
    ordner = kopie(tmp_path)
    erwartet = json.loads((ordner / ERWARTET).read_text(encoding="utf-8"))
    erwartet["version"] = "0.9.0"
    (ordner / ERWARTET).write_text(json.dumps(erwartet), encoding="utf-8")

    (meldung,) = pruefe(ordner)
    assert "für Version 0.9.0 bestätigt" in meldung
    assert f"hat Version {VERSION}" in meldung

    bestaetige(ordner, "Test")
    assert pruefe(ordner) == []


def test_ein_geaenderter_quelltext_braucht_eine_neue_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Auch wenn alle Ergebnisse gleich bleiben: Je Version gibt es genau einen Code."""
    ordner = kopie(tmp_path)
    geaendert = {**quelltext(), "spektrum.py": quelltext()["spektrum.py"] + "\nGRENZE = 1\n"}
    monkeypatch.setattr(pruefdateien, "quelltext", lambda: geaendert)

    assert pruefe(ordner) == [
        f"Der Code der Rechenvorschrift hat sich geändert, die Version {VERSION} nicht",
        "spektrum.py hat sich geändert, seine Nummer in rechnungen.py nicht",
    ]
    with pytest.raises(NichtBestaetigt, match=r"spektrum\.py"):
        bestaetige(ordner, "Test")

    monkeypatch.setitem(MODULE, "spektrum.py", MODULE["spektrum.py"] + 1)
    bestaetige(ordner, "Test")
    assert pruefe(ordner) == []


def test_andere_werte_bei_gleicher_kennung_lassen_sich_nicht_bestaetigen(tmp_path: Path) -> None:
    """Etwa wenn die Auswertung ein anderes Signal übergibt: Kein Modul hat sich geändert."""
    ordner = kopie(tmp_path)
    erwartet = json.loads((ordner / ERWARTET).read_text(encoding="utf-8"))
    datei = erwartet["dateien"]["alle_regelkreise"]
    datei["regelguete"]["druck"]["rmse"] += 0.1
    datei["datei"]["steifigkeit_n_je_mm"] = 1.0  # sie misst keine Kraft
    (ordner / ERWARTET).write_text(json.dumps(erwartet), encoding="utf-8")

    with pytest.raises(NichtBestaetigt) as fehler:
        bestaetige(ordner, "Test")
    assert "die Kennung von regelguete/druck ist gleich" in str(fehler.value)
    assert "die Kennung von steifigkeit ist gleich" in str(fehler.value)

    # Mit neuen Kennungen ist die Änderung gewollt
    for name in ("regelguete/druck", "steifigkeit"):
        erwartet["rechnungen"][name] = "vorher"
    (ordner / ERWARTET).write_text(json.dumps(erwartet), encoding="utf-8")
    bestaetige(ordner, "Test")
    assert pruefe(ordner) == []


def test_kommentare_brauchen_keine_neue_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ordner = kopie(tmp_path)
    vorher = quelltext()["regelguete.py"]
    anders = vorher.replace("import numpy as np", "import numpy as np  # neuer Kommentar")
    anders = anders.replace('"""', '"""Ein anderer Docstring. ', 1)
    assert anders != vorher
    monkeypatch.setattr(pruefdateien, "quelltext", lambda: {**quelltext(), "regelguete.py": anders})

    assert pruefe(ordner) == []


def test_aufruf_von_hand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ordner = kopie(tmp_path)
    monkeypatch.setattr("sys.argv", ["pruefdateien", str(ordner)])
    main()
    assert "stimmen" in capsys.readouterr().out

    (ordner / "zwei_laststufen.npz").unlink()
    with pytest.raises(SystemExit):
        main()
    assert "neue Version" in capsys.readouterr().out

    monkeypatch.setattr("sys.argv", ["pruefdateien", str(ordner), "--bestaetigen", "Test"])
    main()
    assert pruefe(ordner) == []
