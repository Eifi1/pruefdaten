"""Die Regeln der Profillaufüberwachung, ohne Datenbank."""

from datetime import UTC, datetime, timedelta
from typing import Any

from pruefdaten_plattform.betrieb.laufzahlen import Laufzahlen, Verletzung
from pruefdaten_plattform.betrieb.messrechner import Laufend, LaufendeRegelguete, Messrechner
from pruefdaten_plattform.betrieb.profillauf import (
    GRENZEN,
    Grenze,
    beurteile,
    laufend_verletzt,
    laufende_je_versuch,
    zustand,
)
from pruefdaten_plattform.grenzen import pruefe

JETZT = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
UEBLICH = {g.regelkreis: g for g in GRENZEN}


def laufend(vor: timedelta, regelguete: list[LaufendeRegelguete] | None = None) -> Laufend:
    return Laufend(
        datei="P1-V001_0007.tdms.tmp",
        groesse_byte=1000,
        geaendert=JETZT - vor,
        regelguete=regelguete or [],
    )


def lauf(**anders: Any) -> Laufzahlen:
    """Ein Dauerlauf mit 7 von 20 Lastzyklen, alle halbe Minute einer."""
    werte: dict[str, Any] = {
        "versuch_id": 1,
        "versuch": "P1-V001",
        "pruefstand": "P1",
        "geplant": 20,
        "lastzyklen": 7,
        "letzter_lastzyklus": 7,
        "erster_start": JETZT - timedelta(minutes=4),
        "letzter_start": JETZT - timedelta(minutes=1),
        "takt_s": 30.0,
    }
    return Laufzahlen(**(werte | anders))


def rechner(pruefstand: str, *schreibt: Laufend) -> Messrechner:
    return Messrechner(
        pruefstand=pruefstand,
        letzter_kontakt=JETZT,
        laufend=list(schreibt),
        wartet_auf_hochladen=0,
        wartend=[],
        wartet_auf_quittung=0,
        lokal_vorhanden=0,
        freier_platz_byte=None,
        aufbewahrung_tage=None,
        lokal_geloescht=0,
        unlesbar=False,
    )


def test_innerhalb_der_grenzen_ist_nichts_zu_sagen() -> None:
    assert pruefe("kraft", 0.9990, 0.05) is None
    assert pruefe("unbekannt", 0.1, 0.9) is None  # ohne Grenze keine Meldung


def test_eine_verletzte_grenze_wird_benannt() -> None:
    assert pruefe("kraft", 0.9812, 0.05) == "kraft: R² 0.9812 unter 0.9950"
    assert pruefe("kraft", 0.999, 0.134) == (
        "kraft: grösste Abweichung 13.4 % der Amplitude, erlaubt 10.0 %"
    )


def test_ein_lauf_der_gerade_schreibt_laeuft() -> None:
    assert zustand(lauf(), laufend(timedelta(seconds=5)), JETZT)[0] == "laeuft"


def test_schreibt_er_nicht_mehr_stockt_er() -> None:
    vor = timedelta(minutes=11)

    assert zustand(lauf(), laufend(vor), JETZT) == ("stockt", JETZT - vor)


def test_ein_langsamer_takt_verschiebt_die_frist() -> None:
    """Bei einer Stunde je Lastzyklus stockt nichts nach elf Minuten Pause."""
    kurz, lang = JETZT - timedelta(minutes=50), JETZT - timedelta(hours=4)

    assert zustand(lauf(takt_s=3600.0, letzter_start=kurz), None, JETZT)[0] == "laeuft"
    assert zustand(lauf(takt_s=3600.0, letzter_start=lang), None, JETZT)[0] == "stockt"


def test_nach_einem_tag_ruht_er_und_mit_allen_lastzyklen_ist_er_beendet() -> None:
    lange_her = JETZT - timedelta(days=2)

    assert zustand(lauf(letzter_start=lange_her), None, JETZT)[0] == "ruht"
    assert zustand(lauf(letzter_start=None), None, JETZT) == ("ruht", None)
    assert zustand(lauf(letzter_lastzyklus=20), None, JETZT)[0] == "beendet"


def test_geschriebenes_gehoert_zum_juengsten_lauf_seines_pruefstands() -> None:
    schreibt = laufend(timedelta(seconds=5))
    alt = lauf(versuch_id=1, letzter_start=JETZT - timedelta(days=3))
    neu = lauf(versuch_id=2)
    fremd = lauf(versuch_id=3, pruefstand="P2")

    assert laufende_je_versuch([alt, neu, fremd], [rechner("P1", schreibt), rechner("P2")]) == {
        2: schreibt
    }
    # Ist der jüngste zu Ende, beginnt gerade ein neuer, von dem noch nichts angekommen ist
    fertig = lauf(versuch_id=2, letzter_lastzyklus=20)
    assert laufende_je_versuch([alt, fertig], [rechner("P1", schreibt)]) == {}


def test_fortschritt_und_voraussichtliches_ende() -> None:
    p = beurteile(lauf(uebliche_groesse=4000.0), laufend(timedelta(seconds=5)), UEBLICH, JETZT)

    assert (p.zustand, p.lastzyklen, p.lastzyklen_geplant) == ("laeuft", 7, 20)
    assert p.laufend is not None
    assert p.laufend.anteil == 0.25
    # 13 Lastzyklen zu 30 Sekunden, gezählt ab höchstens einem Takt zurück
    assert p.voraussichtliches_ende == JETZT - timedelta(seconds=30) + 13 * timedelta(seconds=30)
    fertig = beurteile(lauf(letzter_lastzyklus=20), None, UEBLICH, JETZT)
    assert fertig.voraussichtliches_ende is None


def test_ein_laufender_lastzyklus_ist_nie_ganz_fertig() -> None:
    p = beurteile(lauf(uebliche_groesse=500.0), laufend(timedelta(seconds=5)), UEBLICH, JETZT)

    assert p.laufend is not None
    assert p.laufend.anteil == 0.99


def test_gezeigt_werden_nur_grenzen_die_es_an_diesem_lauf_gibt() -> None:
    eigene = Grenze(regelkreis="weg", r2_mindestens=0.9, abweichung_hoechstens=0.2, eigen=True)
    mit_eigener = UEBLICH | {"weg": eigene}
    schreibt = laufend(
        timedelta(seconds=5),
        [LaufendeRegelguete(regelkreis="druck", r2=1.0, abweichung_anteil=0.0, werte=5000)],
    )

    gezeigt = beurteile(
        lauf(regelkreise=frozenset({"kraft"})), schreibt, mit_eigener, JETZT
    ).grenzen

    assert {g.regelkreis for g in gezeigt} == {"kraft", "weg", "druck"}
    assert len(beurteile(lauf(), None, UEBLICH, JETZT).grenzen) == len(GRENZEN)  # noch unbekannt


def test_eine_ueberschreitung_nennt_was_verletzt_ist() -> None:
    p = beurteile(
        lauf(verletzungen=25, juengste_verletzungen=(Verletzung(11, 7, "kraft", 0.98, 0.05),)),
        None,
        UEBLICH,
        JETZT,
    )

    assert p.ueberschreitungen == 25  # alle gezählt, nicht nur die mitgelieferten
    (u,) = p.juengste_ueberschreitungen
    assert (u.datei_id, u.lastzyklus, u.text) == (11, 7, "kraft: R² 0.9800 unter 0.9950")


def test_ein_laufender_lastzyklus_wird_erst_ab_genug_werten_beurteilt() -> None:
    grenzen = {"kraft": Grenze(regelkreis="kraft", r2_mindestens=0.995, abweichung_hoechstens=0.1)}
    schlecht = LaufendeRegelguete(regelkreis="kraft", r2=0.89, abweichung_anteil=0.34, werte=5000)

    assert laufend_verletzt([schlecht], grenzen) == (
        "kraft: R² 0.8900 unter 0.9950, grösste Abweichung 34.0 % der Amplitude, erlaubt 10.0 %"
    )
    assert laufend_verletzt([schlecht.model_copy(update={"werte": 50})], grenzen) is None
    assert laufend_verletzt([], grenzen) is None
