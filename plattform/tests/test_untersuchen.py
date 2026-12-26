"""Klassifizieren und Auswerten einer Datei, ohne Datenbank und ohne Speicher."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from messdatei import KOPF, STEIFIGKEIT_N_JE_MM, Schreiber
from pruefdaten_plattform.regeln import GRUNDSTOCK
from pruefdaten_plattform.untersuchen import Quarantaene, Untersuchung, untersuche


def geprueft(pfad: Path, pruefstand: str = "P1") -> Untersuchung:
    befund = untersuche(pfad, pruefstand, GRUNDSTOCK)
    assert isinstance(befund, Untersuchung), befund
    return befund


def quarantaene(pfad: Path, pruefstand: str = "P1") -> Quarantaene:
    befund = untersuche(pfad, pruefstand, GRUNDSTOCK)
    assert isinstance(befund, Quarantaene), befund
    return befund


def test_stammdaten_kommen_aus_dem_dateikopf(rigcontrol: Schreiber) -> None:
    s = geprueft(rigcontrol()).stammdaten

    assert (s.messprogramm, s.versuch, s.auftrag, s.projekt, s.pruefling) == (
        "RigControl",
        "P1-V001",
        "A-2026-017",
        "PR-101",
        "PL-4711",
    )
    assert (s.lastzyklus, s.lastzyklen_geplant) == (3, 20)
    assert s.startzeit == datetime(2026, 3, 4, 8, 1, tzinfo=UTC)  # ohne Zeitzone gilt UTC


def test_kennwerte_der_datei(rigcontrol: Schreiber) -> None:
    k = geprueft(rigcontrol()).kennwerte

    assert k.datei.abtastrate_hz == pytest.approx(1000.0)
    assert k.datei.dauer_s == pytest.approx(4.0)
    assert k.grund["kraft_ist"].maximum == pytest.approx(0.98 * 6000.0, rel=1e-3)
    assert k.zusatz["kraft_ist", "hauptfrequenz"] == pytest.approx(2.0)
    assert k.datei.steifigkeit_n_je_mm == pytest.approx(STEIFIGKEIT_N_JE_MM)
    assert k.datei.anzahl_schwingspiele == 8  # vier Sekunden bei zwei Hertz
    assert k.regelguete["kraft"].groesste_abweichung == pytest.approx(0.02 * 6000.0, rel=1e-3)
    assert "leistung" in k.grund  # berechneter Kanal


def test_zeitachse_als_eigenschaft_des_kanals(testsuite: Path) -> None:
    befund = geprueft(testsuite, "P2")

    assert befund.stammdaten.messprogramm == "TestSuite"
    assert befund.stammdaten.lastzyklus == 7
    assert befund.stammdaten.startzeit == datetime(2026, 3, 4, 8, 1, tzinfo=UTC)
    assert befund.kennwerte.datei.abtastrate_hz == pytest.approx(500.0)
    assert befund.kennwerte.grund["kraft_ist"].maximum == pytest.approx(0.98 * 6000.0, rel=1e-3)


def test_andere_einheit_wird_umgerechnet(rigcontrol: Schreiber) -> None:
    in_newton = geprueft(rigcontrol()).kennwerte
    in_kilonewton = geprueft(
        rigcontrol(
            einheiten={"kraft_soll": "kN", "kraft_ist": "kN"},
            faktoren={"kraft_soll": 0.001, "kraft_ist": 0.001},
        )
    ).kennwerte

    assert in_kilonewton.grund["kraft_ist"].maximum == pytest.approx(
        in_newton.grund["kraft_ist"].maximum
    )
    assert in_kilonewton.datei.steifigkeit_n_je_mm == pytest.approx(STEIFIGKEIT_N_JE_MM)
    assert (
        in_kilonewton.kollektiv["kraft_ist"].anzahl == in_newton.kollektiv["kraft_ist"].anzahl
    ).all()


def test_fehlender_kanal_laesst_nur_seine_kennwerte_weg(rigcontrol: Schreiber) -> None:
    k = geprueft(rigcontrol(ohne=frozenset({"temperatur", "geschwindigkeit"}))).kennwerte

    assert "temperatur" not in k.grund
    assert "leistung" not in k.grund
    assert k.datei.arbeit_j is None
    assert k.datei.steifigkeit_n_je_mm == pytest.approx(STEIFIGKEIT_N_JE_MM)


def test_vorschau_enthaelt_jeden_kanal_in_der_einheit_des_verzeichnisses(
    rigcontrol: Schreiber,
) -> None:
    vorschau = json.loads(geprueft(rigcontrol()).vorschau)

    assert set(vorschau["kanaele"]) == {
        "kraft_soll",
        "kraft_ist",
        "weg",
        "geschwindigkeit",
        "temperatur",
    }
    assert vorschau["kanaele"]["kraft_ist"]["einheit"] == "N"
    assert max(vorschau["kanaele"]["kraft_ist"]["maximum"]) == pytest.approx(5880.0, rel=1e-3)


# --- Quarantäne --------------------------------------------------------------------------


def test_unbekannte_einheit_wird_nicht_geraten(rigcontrol: Schreiber) -> None:
    befund = quarantaene(rigcontrol(einheiten={"kraft_ist": "lbf"}))

    assert "«lbf»" in befund.grund
    assert befund.stammdaten is not None  # der Versuch ist trotzdem bekannt
    assert befund.stammdaten.versuch == "P1-V001"
    assert befund.schritt == "vereinheitlichen"
    assert befund.zeiten.erkannt_am is not None
    assert befund.zeiten.vereinheitlicht_am is None


def test_pruefstand_in_schluessel_und_dateikopf_muessen_uebereinstimmen(
    rigcontrol: Schreiber,
) -> None:
    befund = quarantaene(rigcontrol(), pruefstand="P7")

    assert befund.grund == (
        "Prüfstand im Schlüssel (P7) und im Dateikopf (P1) stimmen nicht überein"
    )
    assert befund.stammdaten is None


def test_ohne_versuch_im_dateikopf(rigcontrol: Schreiber) -> None:
    kopf = {name: wert for name, wert in KOPF.items() if name != "Versuch"}

    assert quarantaene(rigcontrol(kopf=kopf)).grund == "Im Dateikopf fehlt der Versuch"


def test_kanaele_verschiedener_laenge(rigcontrol: Schreiber) -> None:
    befund = quarantaene(rigcontrol(gekuerzt=frozenset({"weg"})))

    assert befund.grund == "Die Kanäle der Datei haben verschieden viele Werte"
    assert befund.schritt == "vereinheitlichen"


@pytest.mark.filterwarnings("ignore:invalid value encountered")  # 0 mal unendlich
@pytest.mark.parametrize("luecke", [float("nan"), float("inf")])
def test_messwerte_ohne_zahl_gehen_nicht_als_geprueft_durch(
    rigcontrol: Schreiber, luecke: float
) -> None:
    """Mit NaN fiele jeder Vergleich mit einer Grenze zugunsten der Datei aus."""
    befund = quarantaene(rigcontrol(faktoren={"weg": luecke}))

    assert befund.grund.startswith("Messwerte fehlen oder sind unendlich (NaN) in: ")
    assert befund.schritt == "vereinheitlichen"


def test_fremdes_messprogramm(rigcontrol: Schreiber) -> None:
    befund = quarantaene(rigcontrol(ohne=frozenset({"kraft_ist"})))

    assert befund.grund == "Keine Regel passt auf die Datei (Gruppen: Messung)"
    assert (befund.schritt, befund.zeiten.erkannt_am) == ("erkennen", None)


def test_die_schritte_tragen_ihre_zeit(rigcontrol: Schreiber) -> None:
    uhr = iter(datetime(2026, 3, 4, 8, 0, s, tzinfo=UTC) for s in range(10))
    begonnen: list[str] = []

    befund = untersuche(
        rigcontrol(), "P1", GRUNDSTOCK, uhr=lambda: next(uhr), schritt=begonnen.append
    )

    assert isinstance(befund, Untersuchung)
    assert [z.second for z in vars(befund.zeiten).values()] == [0, 1, 2]
    assert begonnen == ["erkennen", "vereinheitlichen", "rechnen"]


def test_keine_messdatei(tmp_path: Path) -> None:
    pfad = tmp_path / "notiz.tdms"
    pfad.write_text("Das ist keine Messdatei.")

    assert quarantaene(pfad).grund.startswith("Die Datei lässt sich nicht als TDMS lesen")


def test_schluessel_ohne_pruefstand(rigcontrol: Schreiber) -> None:
    assert "Aufbau rohdaten/" in quarantaene(rigcontrol(), pruefstand="unbekannt").grund
