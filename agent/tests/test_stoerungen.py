"""Eine Störung an einer Datei oder in einem Schritt hält den Übergabedienst nicht an."""

import json
import sqlite3
from pathlib import Path

import pytest

from messrechner import MORGEN, Messrechner, spaeter
from pruefdaten_agent import dienst

SCHLUESSEL = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"
DATEI = "P1-V001_0001.tdms"


def test_eine_gesperrte_datei_haelt_die_anderen_nicht_auf(
    rechner: Messrechner, monkeypatch: pytest.MonkeyPatch
) -> None:
    rechner.schreibe("a.tdms", b"gesperrt")
    rechner.schreibe("b.tdms", b"frei")
    echt = dienst.sha256

    def gesperrt(pfad: Path) -> str:
        if pfad.name == "a.tdms":
            raise PermissionError("wird von einem anderen Prozess verwendet")
        return echt(pfad)

    monkeypatch.setattr(dienst, "sha256", gesperrt)
    bericht = rechner.dienst.durchlauf(MORGEN)

    assert bericht.hochgeladen == ["b.tdms"]
    assert "anderen Prozess" in bericht.fehler["a.tdms"]
    zeichen = json.loads(rechner.speicher.fassungen["lebenszeichen/P1.json"][-1])
    assert [w["datei"] for w in zeichen["wartend"]] == ["a.tdms"]

    monkeypatch.undo()
    assert rechner.dienst.durchlauf(spaeter(minutes=1)).hochgeladen == ["a.tdms"]


def test_eine_unlesbare_quittung_gilt_nicht_und_haelt_nichts_an(rechner: Messrechner) -> None:
    rechner.schreibe("a.tdms", b"a")
    rechner.schreibe("b.tdms", b"b")
    rechner.dienst.durchlauf(MORGEN)
    a, b = rechner.speicher.rohdaten()
    rechner.quittiere(a, b"a")
    rechner.quittiere(b, b"b")
    quittung = next(k for k in rechner.speicher.fassungen if a in k and k != a)
    rechner.speicher.fassungen[quittung] = [b"{halb"]

    bericht = rechner.dienst.durchlauf(spaeter(hours=1))

    assert bericht.bestaetigt == ["b.tdms"]
    assert "JSONDecodeError" in bericht.fehler["a.tdms"]


def test_was_sich_nicht_loeschen_laesst_bleibt_bis_zum_naechsten_durchlauf(
    rechner: Messrechner, monkeypatch: pytest.MonkeyPatch
) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten")
    rechner.dienst.durchlauf(spaeter(hours=1))

    def gesperrt(pfad: Path) -> None:
        raise PermissionError("gesperrt")

    monkeypatch.setattr(Path, "unlink", gesperrt)
    bericht = rechner.dienst.durchlauf(spaeter(days=30))
    monkeypatch.undo()

    assert bericht.geloescht == []
    assert "gesperrt" in bericht.fehler[DATEI]
    assert rechner.lokal() == [DATEI]
    assert rechner.dienst.durchlauf(spaeter(days=30, hours=1)).geloescht == [DATEI]


def test_scheitert_ein_schritt_kommt_das_lebenszeichen_trotzdem(
    rechner: Messrechner, monkeypatch: pytest.MonkeyPatch
) -> None:
    def kaputt() -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(rechner.journal, "zu_berichten", kaputt)
    bericht = rechner.dienst.durchlauf(MORGEN)

    assert "locked" in bericht.fehler["Schritt Bericht"]
    assert "lebenszeichen/P1.json" in rechner.speicher.fassungen
