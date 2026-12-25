"""Die Regeln der Profillaufüberwachung, ohne Datenbank."""

from datetime import UTC, datetime, timedelta

from pruefdaten_plattform.grenzen import pruefe
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.profillauf import _laufend_verletzt, _zustand

JETZT = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


def laufend(vor: timedelta) -> m.Laufend:
    return m.Laufend(datei="P1-V001_0007.tdms.tmp", groesse_byte=1000, geaendert=JETZT - vor)


def test_innerhalb_der_grenzen_ist_nichts_zu_sagen() -> None:
    assert pruefe("kraft", 0.9990, 0.05) is None
    assert pruefe("unbekannt", 0.1, 0.9) is None  # ohne Grenze keine Meldung


def test_eine_verletzte_grenze_wird_benannt() -> None:
    assert pruefe("kraft", 0.9812, 0.05) == "kraft: R² 0.9812 unter 0.9950"
    assert pruefe("kraft", 0.999, 0.134) == (
        "kraft: grösste Abweichung 13.4 % der Amplitude, erlaubt 10.0 %"
    )


def test_ein_lauf_der_gerade_schreibt_laeuft() -> None:
    assert _zustand(JETZT, laufend(timedelta(seconds=5)), None, 30.0, beendet=False)[0] == "laeuft"


def test_schreibt_er_nicht_mehr_stockt_er() -> None:
    zustand, seit = _zustand(JETZT, laufend(timedelta(minutes=11)), None, 30.0, beendet=False)

    assert (zustand, seit) == ("stockt", JETZT - timedelta(minutes=11))


def test_ein_langsamer_takt_verschiebt_die_frist() -> None:
    """Bei einer Stunde je Lastzyklus stockt nichts nach elf Minuten Pause."""
    letzter = JETZT - timedelta(minutes=50)

    assert _zustand(JETZT, None, letzter, 3600.0, beendet=False)[0] == "laeuft"
    assert _zustand(JETZT, None, letzter - timedelta(hours=3), 3600.0, beendet=False)[0] == "stockt"


def test_nach_einem_tag_ruht_er_und_mit_allen_lastzyklen_ist_er_beendet() -> None:
    lange_her = JETZT - timedelta(days=2)

    assert _zustand(JETZT, None, lange_her, 30.0, beendet=False)[0] == "ruht"
    assert _zustand(JETZT, None, lange_her, 30.0, beendet=True)[0] == "beendet"


def test_ein_laufender_lastzyklus_wird_erst_ab_genug_werten_beurteilt() -> None:
    grenzen = {
        "kraft": m.Grenze(regelkreis="kraft", r2_mindestens=0.995, abweichung_hoechstens=0.1)
    }
    schlecht = m.LaufendeRegelguete(regelkreis="kraft", r2=0.89, abweichung_anteil=0.34, werte=5000)

    assert _laufend_verletzt([schlecht], grenzen) == (
        "kraft: R² 0.8900 unter 0.9950, grösste Abweichung 34.0 % der Amplitude, erlaubt 10.0 %"
    )
    assert _laufend_verletzt([schlecht.model_copy(update={"werte": 50})], grenzen) is None
    assert _laufend_verletzt([], grenzen) is None
