"""Wer wozu eine Meldung bekommt, ohne Datenbank."""

from datetime import UTC, datetime, timedelta
from typing import Any

from pruefdaten_plattform.betrieb import meldungen
from pruefdaten_plattform.betrieb.messrechner import LiegenGeblieben, Messrechner, Wartend
from pruefdaten_plattform.betrieb.profillauf import (
    LaufenderLastzyklus,
    Profillauf,
    Ueberschreitung,
)

JETZT = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
STUNDE = timedelta(hours=1)


def rechner(**anders: Any) -> Messrechner:
    werte: dict[str, Any] = {
        "pruefstand": "P1",
        "letzter_kontakt": JETZT - timedelta(minutes=1),
        "laufend": [],
        "wartet_auf_hochladen": 0,
        "wartend": [],
        "wartet_auf_quittung": 0,
        "lokal_vorhanden": 0,
        "freier_platz_byte": None,
        "aufbewahrung_tage": None,
        "lokal_geloescht": 0,
        "unlesbar": False,
    }
    return Messrechner(**(werte | anders))


def lauf(**anders: Any) -> Profillauf:
    werte: dict[str, Any] = {
        "versuch_id": 4,
        "versuch": "P1-V001",
        "pruefstand": "P1",
        "zustand": "laeuft",
        "seit": JETZT,
        "lastzyklen": 7,
        "letzter_lastzyklus": 7,
        "lastzyklen_geplant": 20,
        "erster_start": JETZT,
        "letzter_start": JETZT,
        "takt_s": 30.0,
        "voraussichtliches_ende": None,
        "laufend": None,
        "ueberschreitungen": 0,
        "juengste_ueberschreitungen": [],
        "grenzen": [],
    }
    return Profillauf(**(werte | anders))


def ueberschreitung(lastzyklus: int) -> Ueberschreitung:
    return Ueberschreitung(
        datei_id=11,
        lastzyklus=lastzyklus,
        regelkreis="kraft",
        r2=0.9,
        abweichung_anteil=0.1,
        text="x",
    )


def kurz(gefunden: list[meldungen.Meldung]) -> list[tuple[str, str]]:
    return [(m.art, m.zustaendig) for m in gefunden]


def test_ein_messrechner_meldet_sich_nicht_mehr() -> None:
    stumm = rechner(letzter_kontakt=JETZT - 2 * STUNDE, wartet_auf_hochladen=3)
    kaputt = rechner(pruefstand="P2", letzter_kontakt=None, unlesbar=True)

    gefunden = meldungen.zu_messrechnern([rechner(), stumm, kaputt], JETZT)

    # Was ein stummer Rechner zuletzt sagte, zählt nicht mehr
    assert kurz(gefunden) == [("messrechner", "verwaltung")] * 2
    assert gefunden[0].text == "Der Messrechner von P1 meldet sich nicht"
    assert gefunden[1].text == "Das Lebenszeichen des Messrechners von P2 lässt sich nicht lesen"


def test_was_nicht_hochgeht_nennt_den_fehler() -> None:
    alt = Wartend(datei="a.tdms", fertig_seit=JETZT - STUNDE, groesse_byte=1, fehler="Netz weg")

    (m,) = meldungen.zu_messrechnern([rechner(wartet_auf_hochladen=2, wartend=[alt])], JETZT)

    assert m.art == "nicht_hochgeladen"
    assert m.text == "P1: 2 fertige Dateien gehen nicht hoch, zuletzt «Netz weg»"
    assert m.seit == JETZT - STUNDE


def test_nur_ohne_entscheid_wartet_eine_liegen_gebliebene_auf_jemanden() -> None:
    offen = LiegenGeblieben(
        pruefstand="P1", datei="a.tmp", groesse_byte=1, letzte_aenderung=JETZT, gemeldet_am=JETZT
    )
    entschieden = offen.model_copy(update={"entscheid": "verwerfen"})

    assert kurz(meldungen.zu_liegen_gebliebenen([offen, entschieden])) == [
        ("liegen_geblieben", "pruefen")
    ]


def test_zum_profillauf_zaehlt_nur_der_juengste_lastzyklus() -> None:
    laeuft_schlecht = LaufenderLastzyklus(
        datei="b.tmp", groesse_byte=1, geaendert=JETZT, anteil=0.5, verletzt="kraft: schlecht"
    )

    assert meldungen.zu_profillaeufen([lauf()]) == []
    assert kurz(
        meldungen.zu_profillaeufen(
            [
                lauf(zustand="stockt"),
                lauf(laufend=laeuft_schlecht),
                lauf(juengste_ueberschreitungen=[ueberschreitung(7), ueberschreitung(6)]),
                lauf(juengste_ueberschreitungen=[ueberschreitung(6)]),  # seither wieder gut
            ]
        )
    ) == [
        ("profil_stockt", "pruefen"),
        ("regelguete_laufend", "pruefen"),
        ("regelguete", "pruefen"),
    ]


def test_der_abgleich_ist_nach_einer_stunde_faellig() -> None:
    assert meldungen.zum_abgleich(JETZT - STUNDE, None, JETZT) == []
    assert kurz(meldungen.zum_abgleich(JETZT - 2 * STUNDE, None, JETZT)) == [
        ("abgleich", "verwaltung")
    ]
    # Eine frische Umgebung ohne jeden Lauf: Es zählt die erste Datei
    assert meldungen.zum_abgleich(None, None, JETZT) == []
    assert meldungen.zum_abgleich(None, JETZT, JETZT) == []
    assert len(meldungen.zum_abgleich(None, JETZT - 2 * STUNDE, JETZT)) == 1


def test_eine_version_ohne_freigabe_stoert_erst_wenn_es_etwas_zu_sehen_gaebe() -> None:
    assert meldungen.zur_rechenvorschrift("1.2.0", freigegeben=False, geprueft=0) == []
    assert meldungen.zur_rechenvorschrift("1.2.0", freigegeben=True, geprueft=5) == []
    assert kurz(meldungen.zur_rechenvorschrift("1.2.0", freigegeben=False, geprueft=5)) == [
        ("freigabe", "fachverantwortung")
    ]


def test_ein_kunde_mit_alter_fassung() -> None:
    m = meldungen.zur_weitergabe("V-1", "/vergleiche/1", "Kunde A", hat=1, gilt=2, seit=JETZT)
    ohne = meldungen.zur_weitergabe("V-1", "/vergleiche/1", "Kunde B", hat=None, gilt=2, seit=None)

    assert m.text == "V-1: Kunde A hat Fassung 1, gültig ist Fassung 2"
    assert ohne.text == "V-1: Kunde B hat keine Fassung, gültig ist Fassung 2"
