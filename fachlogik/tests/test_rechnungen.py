"""Welche Rechnung sich geändert hat und welche Signale das betrifft."""

import ast
from dataclasses import replace

from pruefdaten_fachlogik.herkunft import quelltext
from pruefdaten_fachlogik.rechnungen import MODULE, Unterschied, rechnungen, unterschiede
from pruefdaten_fachlogik.verzeichnis import KANAELE

NUR_KRAFT = {"kraft_soll", "kraft_ist", "weg", "geschwindigkeit", "temperatur"}


def test_gleiche_versionen_rechnen_dasselbe() -> None:
    assert unterschiede(rechnungen(), rechnungen()) == []


def test_jede_rechnung_kommt_einmal_vor_und_nennt_bekannte_signale() -> None:
    alle = rechnungen()
    bekannt = {k.signal for k in KANAELE if k.art == "gemessen"}

    assert len({r.name for r in alle}) == len(alle)
    assert {s for r in alle for s in r.braucht} <= bekannt


def test_ein_neuer_regelkreis_betrifft_nur_dateien_mit_soll_und_ist() -> None:
    neu = rechnungen()
    alt = [r for r in neu if r.name != "regelguete/druck"]

    assert unterschiede(alt, neu) == [
        Unterschied("Regelgüte Druck", "neu", ("druck_soll", "druck_ist"))
    ]
    (anders,) = unterschiede(alt, neu)
    assert not anders.betrifft(NUR_KRAFT)
    assert not anders.betrifft({"druck_ist"})
    assert anders.betrifft({"druck_soll", "druck_ist", "weg"})


def test_eine_geaenderte_formel_betrifft_alle_dateien_mit_ihren_signalen() -> None:
    alt = rechnungen()
    neu = [replace(r, kennung="steifigkeit 2") if r.name == "steifigkeit" else r for r in alt]

    (anders,) = unterschiede(alt, neu)

    assert anders.art == "geaendert"
    assert anders.betrifft(NUR_KRAFT)
    assert not anders.betrifft({"kraft_ist"})


def test_eine_entfallene_rechnung_wird_genannt() -> None:
    alle = rechnungen()

    assert [u.art for u in unterschiede(alle, alle[1:])] == ["entfallen"]


def test_rechenmodule_stehen_fuer_sich() -> None:
    """Sonst änderte ein Modul das Ergebnis eines anderen, ohne dass dessen Nummer steigt."""
    dateien = quelltext()
    for name in MODULE:
        herkunft = {
            k.module
            for k in ast.walk(ast.parse(dateien[name]))
            if isinstance(k, ast.ImportFrom) and (k.module or "").startswith("pruefdaten")
        }
        assert herkunft <= {"pruefdaten_fachlogik"}, name


def test_die_auswertung_ruft_kein_modul_ohne_nummer_auf() -> None:
    baum = ast.parse(quelltext()["auswertung.py"])
    module = {
        k.module.removeprefix("pruefdaten_fachlogik.") + ".py"
        for k in ast.walk(baum)
        if isinstance(k, ast.ImportFrom)
        and k.module
        and k.module.startswith("pruefdaten_fachlogik.")
    }

    assert module - {"verzeichnis.py"} == set(MODULE)
