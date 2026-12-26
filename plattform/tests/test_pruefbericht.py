"""Prüfbericht ohne Datenbank und ohne LuaLaTeX: Text für TeX, Auswahl der Punkte, Vorlage."""

import copy
import json
import xml.etree.ElementTree as ElementTree
from datetime import UTC, datetime
from typing import Any

import pytest

from pruefdaten_plattform.pruefbericht.anhang import Tabelle, als_csv
from pruefdaten_plattform.pruefbericht.daten import (
    Stufe,
    bereiche,
    summenlinie,
)
from pruefdaten_plattform.pruefbericht.grundlage import Gerechnet, Grenzpaar, Grundlage
from pruefdaten_plattform.pruefbericht.setzen import (
    Angaben,
    SatzFehler,
    _angaben_xmp,
    als_pdf,
    als_tex,
    gekuerzt,
    kennwert,
    maskiere,
    teilung,
    verduenne,
    zahl,
    zeit,
)
from pruefdaten_plattform.pruefbericht.vergleich import Aenderungen, Angabe, vergleiche


def grundlage(**anders: Any) -> Grundlage:
    werte: dict[str, Any] = {
        "stammdaten": {"versuch": "P1-V001", "lastzyklen_geplant": 3},
        "gerechnet": tuple(Gerechnet(10 + n, n, 1, "1.0.0") for n in (1, 2, 3)),
        "ohne_kennwerte": (),
        "grenzen": {"kraft": Grenzpaar(0.995, 0.1)},
    }
    return Grundlage(**(werte | anders))


def test_fertig_ist_ein_lauf_erst_mit_allen_lastzyklen_und_wenn_nichts_wartet() -> None:
    alle = grundlage().gerechnet

    assert grundlage().fertig
    assert not grundlage(gerechnet=alle[:2]).fertig
    assert not grundlage(stammdaten={"lastzyklen_geplant": None}).fertig
    # Während nachgerechnet wird, und solange eine Nachlieferung wartet
    assert not grundlage(steht_aus=True).fertig
    assert not grundlage(ohne_kennwerte=((13, "eingegangen"),)).fertig
    # Zwei Versionen, die für diesen Dauerlauf dasselbe rechnen
    assert grundlage(gerechnet=(*alle[:2], Gerechnet(13, 3, 1, "1.1.0"))).fertig
    # Eine zusätzliche Datei in der Quarantäne hält den Bericht nicht auf, sie steht darin
    assert grundlage(ohne_kennwerte=((99, "quarantaene"),)).fertig


def test_jede_aenderung_der_grundlage_aendert_ihre_pruefsumme() -> None:
    alle = grundlage().gerechnet
    varianten = [
        grundlage(),
        grundlage(gerechnet=(*alle[:2], Gerechnet(13, 3, 2, "1.0.0"))),
        grundlage(gerechnet=(*alle[:2], Gerechnet(13, 3, 1, "1.1.0"))),
        grundlage(ohne_kennwerte=((99, "quarantaene"),)),
        grundlage(grenzen={"kraft": Grenzpaar(0.999, 0.1, eigen=True)}),
        grundlage(stammdaten={"versuch": "P1-V001", "lastzyklen_geplant": 3, "auftrag": "A"}),
    ]

    assert len({v.pruefsumme for v in varianten}) == len(varianten)
    assert grundlage().pruefsumme == grundlage(steht_aus=True).pruefsumme


def test_fehlende_lastzyklen() -> None:
    lauf = grundlage(
        stammdaten={"lastzyklen_geplant": 9},
        gerechnet=tuple(Gerechnet(n, n, 1, "1.0.0") for n in (1, 2, 3, 5, 6)),
    )
    ohne_plan = grundlage(
        stammdaten={"lastzyklen_geplant": None}, gerechnet=(Gerechnet(1, 3, 1, "1.0.0"),)
    )

    assert bereiche(lauf.fehlend) == "4, 7–9"
    assert bereiche(ohne_plan.fehlend) == "1–2"
    assert bereiche([]) == ""


def test_verduennen_behaelt_ausreisser_und_reihenfolge() -> None:
    punkte = [(n, 0.0) for n in range(1, 10_001)]
    punkte[4_321] = (4_322, -5.0)
    punkte[7_777] = (7_778, 9.0)

    wenige = verduenne(punkte, 1000)

    assert len(wenige) <= 1000
    assert {(4_322, -5.0), (7_778, 9.0)} <= set(wenige)
    assert [n for n, _ in wenige] == sorted(n for n, _ in wenige)
    assert verduenne(punkte[:1000], 1000) == punkte[:1000]
    # Gesetzt wird, was abgelegt ist: Aus JSON kommt ein Punkt als Liste zurück
    assert verduenne(json.loads(json.dumps(punkte)), 1000) == wenige


def test_summenlinie_zaehlt_von_der_groessten_schwingbreite_an() -> None:
    stufen = [Stufe(3000, 0, 2), Stufe(2000, 0, 5), Stufe(2000, 1000, 3)]

    assert summenlinie(stufen) == [(1, 3000), (2, 3000), (2, 2000), (10, 2000)]
    assert summenlinie([]) == []


@pytest.mark.parametrize(
    ("text", "tex"),
    [
        ("P1-V001", "P1-V001"),
        ("50 % & #1", r"50 \% \& \#1"),
        (r"\input{/etc/passwd}", r"\textbackslash{}input\{/etc/passwd\}"),
        ("a_b^c~$", r"a\_\allowbreak{}b\textasciicircum{}c\textasciitilde{}\$"),
        ("Łódź\nZürich", "Łódź Zürich"),
        ("東\x07", "[U+6771][U+0007]"),
        ("a---b", "a-{}-{}-b"),
    ],
)
def test_fremder_text_bleibt_text(text: str, tex: str) -> None:
    assert maskiere(text) == tex


def test_zahlen_in_schweizer_schreibweise() -> None:
    assert zahl(12_345.678, 1) == "12’345.7"
    assert zahl(-1234) == "−1’234"
    assert zahl(-0.0001, 2) == "0.00"
    assert zahl(None) == "–"
    assert [kennwert(w) for w in (23_719.2, 136.84, 23.73, 0.0209)] == [
        "23’719",
        "136.8",
        "23.73",
        "0.021",
    ]


def test_zeiten_in_ortszeit_mit_sommerzeit() -> None:
    assert zeit("2026-01-15T12:00:00+00:00") == "15.01.2026, 13:00"
    assert zeit(datetime(2026, 7, 15, 12, tzinfo=UTC)) == "15.07.2026, 14:00"


def test_lange_aufzaehlung_steht_in_der_uebersicht_gekuerzt() -> None:
    viele = ", ".join(str(n) for n in range(1, 400, 2))

    assert gekuerzt("4, 7–9") == "4, 7–9"
    assert gekuerzt(viele, 12) == "1, 3, 5, 7 und weitere"


def test_teilung_der_achse_ist_ganzzahlig() -> None:
    assert [teilung(s) for s in (0, 8, 19, 4000)] == [1, 1, 5, 500]


DATEN: dict[str, Any] = {
    "stammdaten": {
        "versuch": "P1_V001",
        "pruefstand": "P1",
        "messprogramm": None,
        "auftrag": r"\end{document}",
        "projekt": None,
        "pruefling": "PL",
        "lastzyklen_geplant": None,
    },
    "grundlage": "ab" * 32,
    "ausgewertet": 1,
    "fehlend": "",
    "schwingspiele": None,
    "erster_start": None,
    "letzter_start": None,
    "regelguete": [],
    "verlaeufe": [],
    "kollektive": [],
    "ohne_kennwerte": [],
    "nachgeliefert": [],
    "vorschriften": [],
}


def test_die_vorlage_maskiert_alles_was_aus_daten_kommt() -> None:
    tex = als_tex(DATEN)

    assert tex.count(r"\end{document}") == 1  # nur das der Vorlage
    assert r"\textbackslash{}end\{document\}" in tex
    assert "None" not in tex


def mit_werten(**anders: Any) -> dict[str, Any]:
    r2 = [[1, 0.999], [2, 0.998], [3, 0.997]]
    kreis = {
        "regelkreis": "kraft",
        "name": "Kraft",
        "einheit": "N",
        "grenze": {"r2_mindestens": 0.995, "abweichung_hoechstens": 0.1, "eigen": False},
        "lastzyklen": 3,
        "rmse_mittel": 12.5,
        "ausserhalb": [],
        "r2": r2,
        "abweichung": [[1, 0.05], [2, 0.05], [3, 0.05]],
    }
    verlauf = {
        "name": "Steifigkeit",
        "einheit": "N/mm",
        "punkte": [[1, 23_000.0], [2, 22_000.0], [3, 21_000.0]],
    }
    return copy.deepcopy(
        DATEN
        | {"regelguete": [kreis], "verlaeufe": [verlauf], "vorschriften": [{"version": "1.0.0"}]}
        | anders
    )


def vergleich(alt: dict[str, Any], neu: dict[str, Any]) -> Aenderungen:
    return vergleiche(
        alt, neu, nummer=1, freigegeben_am="2026-01-15T12:00:00+00:00", freigegeben_von="Frieda"
    )


def test_neue_rechenvorschrift_mit_gleichen_werten() -> None:
    neu = mit_werten(vorschriften=[{"version": "1.1.0"}])
    # Rundung in der letzten Stelle ist keine Änderung
    neu["verlaeufe"][0]["punkte"][1][1] = 22_000.000000000004

    ergebnis = vergleich(mit_werten(), neu)

    assert ergebnis.angaben == [Angabe("Rechenvorschrift", "1.0.0", "1.1.0")]
    assert ergebnis.werte_gleich
    assert [(r.verglichen, r.geaendert) for r in ergebnis.reihen] == [(3, 0)] * 3


def test_der_vergleich_nennt_die_groesste_aenderung() -> None:
    neu = mit_werten()
    neu["verlaeufe"][0]["punkte"] = [[1, 23_000.2], [2, 22_000.004], [4, 1.0]]
    neu["regelguete"][0]["r2"][2][1] = 0.99702
    neu["regelguete"][0]["grenze"]["r2_mindestens"] = 0.9975

    ergebnis = vergleich(mit_werten(), neu)
    r2, _, steifigkeit = ergebnis.reihen

    assert not ergebnis.werte_gleich
    assert ergebnis.angaben == [Angabe("Grenze R² Kraft", "mindestens 0.9950", "mindestens 0.9975")]
    assert (r2.lastzyklus, r2.vorher, r2.jetzt) == (3, "0.99700", "0.99702")
    # So viele Stellen, dass man den Unterschied sieht
    assert (steifigkeit.lastzyklus, steifigkeit.vorher, steifigkeit.jetzt) == (
        1,
        "23’000.0 N/mm",
        "23’000.2 N/mm",
    )
    assert (steifigkeit.verglichen, steifigkeit.neu, steifigkeit.weggefallen) == (2, 1, 1)


def test_csv_fuer_excel_und_ohne_formeln() -> None:
    tabelle = Tabelle(
        "t.csv",
        "Inhalt",
        ("Grösse", "Wert", "Zeit"),
        [("Kraft; Ist", 0.1 + 0.2, datetime(2026, 7, 15, 12, tzinfo=UTC)), ("=1+1", -5.0, None)],
    )

    assert als_csv(tabelle).decode("utf-8-sig") == (
        "Grösse;Wert;Zeit\r\n"
        '"Kraft; Ist";0.30000000000000004;2026-07-15 14:00:00+02:00\r\n'
        "'=1+1;-5.0;\r\n"
    )
    assert als_csv(tabelle).startswith(b"\xef\xbb\xbf")


def test_angaben_fuer_das_archiv_sind_gueltiges_xml() -> None:
    moment = datetime(2026, 1, 15, 12, tzinfo=UTC)

    xmp = _angaben_xmp(Angaben("P1 <&> \x07", 2, moment, "Paul", moment, "Frieda"))

    texte = [t.strip() for t in ElementTree.fromstring(xmp).itertext() if t.strip()]
    zeit_utc = "2026-01-15T12:00:00+00:00"
    titel = "Prüfbericht P1 <&> , Fassung 2"
    assert texte == ["3", "B", titel, "Frieda", "de-CH", zeit_utc, zeit_utc]


def test_ohne_lualatex_kommt_eine_klare_meldung(monkeypatch: pytest.MonkeyPatch) -> None:
    def fehlt(*_: object, **__: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr("subprocess.run", fehlt)

    with pytest.raises(SatzFehler, match="nicht installiert"):
        als_pdf("egal", Angaben("P1-V001", 1, datetime.now(UTC), "Test"), {})
