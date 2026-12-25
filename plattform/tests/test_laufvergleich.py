"""Vergleich mehrerer Dauerläufe ohne Datenbank: Bezug, gemeinsame Lastzyklen, Hinweise."""

from dataclasses import replace
from typing import Any

import pytest

from pruefdaten_plattform.pruefbericht.anhang import Tabelle
from pruefdaten_plattform.pruefbericht.daten import (
    Berichtsdaten,
    Kollektiv,
    Punkt,
    Regelguete,
    RegelguetePunkt,
    Stufe,
    Verlauf,
    Vorschrift,
    summenlinie,
)
from pruefdaten_plattform.pruefbericht.grundlage import Grenzpaar
from pruefdaten_plattform.pruefbericht.laufvergleich import (
    Lauf,
    Zeile,
    als_tex,
    anhang,
    diagramme,
    erstelle_vergleich,
    hinweise,
    inhalt_des_vergleichs,
    kennwerte,
    kopfdaten,
    seit_der_letzten,
)


def verlauf(name: str, einheit: str, werte: dict[int, float], *, verhaeltnis: bool) -> Verlauf:
    punkte: list[Punkt] = list(werte.items())
    return Verlauf(
        name=name,
        einheit=einheit,
        erster=punkte[0],
        letzter=punkte[-1],
        kleinster=min(punkte, key=lambda p: p[1]),
        groesster=max(punkte, key=lambda p: p[1]),
        aenderung_anteil=punkte[-1][1] / punkte[0][1] - 1 if verhaeltnis else None,
        punkte=punkte,
    )


def lauf(
    name: str,
    steifigkeit: dict[int, float],
    *,
    grenze: Grenzpaar = Grenzpaar(0.995, 0.1),  # noqa: B008
    version: str = "1.0.0",
    **stammdaten: Any,
) -> Lauf:
    stufen = [Stufe(12_000.0, 0.0, 40 * len(steifigkeit))]
    daten = Berichtsdaten(
        stammdaten={
            "versuch": name,
            "pruefstand": "P1",
            "messprogramm": "RigControl",
            "auftrag": "A-1",
            "projekt": None,
            "pruefling": "PL-1",
            "lastzyklen_geplant": None,
        }
        | stammdaten,
        grundlage="ab" * 32,
        ausgewertet=len(steifigkeit),
        fehlend="",
        schwingspiele=40 * len(steifigkeit),
        erster_start=None,
        letzter_start=None,
        regelguete=[
            Regelguete(
                regelkreis="kraft",
                name="Kraft",
                einheit="N",
                grenze=grenze,
                lastzyklen=2,
                r2_kleinstes=(2, 0.99),
                abweichung_groesste=(2, 0.05),
                rmse_mittel=100.0,
                ausserhalb=[RegelguetePunkt(2, 0.99, 0.05, 100.0, True, False)],
                r2=[(1, 0.999), (2, 0.99)],
                abweichung=[(1, 0.04), (2, 0.05)],
            )
        ],
        verlaeufe=[
            verlauf("Steifigkeit", "N/mm", steifigkeit, verhaeltnis=True),
            verlauf("Temperatur", "°C", {n: 20.0 + n for n in steifigkeit}, verhaeltnis=False),
        ],
        kollektive=[
            Kollektiv("Kraft Ist", "N", 2000.0, len(steifigkeit), 40, stufen, summenlinie(stufen))
        ],
        ohne_kennwerte=[],
        nachgeliefert=[],
        vorschriften=[Vorschrift(version, None, None, len(steifigkeit))],
        tabellen=[Tabelle("a.csv", "Inhalt", ("Lastzyklus",), [(n,) for n in steifigkeit])],
    )
    return Lauf(name, daten, "nicht freigegeben")


KURZ = lauf("P1-V001", {1: 24_000.0, 2: 22_800.0})
LANG = lauf("P1-V002", {1: 24_000.0, 2: 21_600.0, 3: 12_000.0})


def zeile(zeilen: list[Zeile], was: str) -> list[tuple[str, str]]:
    return next([(z.text, z.zusatz) for z in zeile.zellen] for zeile in zeilen if zeile.was == was)


def test_verschieden_lange_laeufe_werden_beim_selben_lastzyklus_verglichen() -> None:
    werte = kennwerte([KURZ, LANG])

    assert zeile(werte, "Steifigkeit (Lastzyklus 2)") == [
        ("22’800 N/mm", ""),
        ("21’600 N/mm", "−5.3 %"),
    ]
    assert zeile(werte, "Steifigkeit, Änderung (Lastzyklus 1 bis 2)") == [
        ("−5.0 %", ""),
        ("−10.0 %", "−5.0 %-Punkte"),
    ]
    # Grad Celsius haben keinen echten Nullpunkt, darum die Differenz und kein Verhältnis
    assert zeile(werte, "Temperatur (Lastzyklus 2)") == [("22.00 °C", ""), ("22.00 °C", "0.00 K")]


def test_der_erste_lauf_ist_der_bezug() -> None:
    werte = kennwerte([LANG, KURZ])

    assert zeile(werte, "Steifigkeit (Lastzyklus 2)") == [
        ("21’600 N/mm", ""),
        ("22’800 N/mm", "+5.6 %"),
    ]


def test_ohne_gemeinsamen_lastzyklus_gibt_es_keinen_vergleich_sondern_einen_hinweis() -> None:
    spaeter = lauf("P1-V003", {8: 1.0, 9: 2.0})

    assert not [z for z in kennwerte([KURZ, spaeter]) if z.was.startswith("Steifigkeit")]
    assert "Steifigkeit: Kein Lastzyklus kommt in allen Läufen vor." in [
        h.text for h in hinweise([KURZ, spaeter])
    ]


def test_fehlt_einem_lauf_ein_verlauf_bleibt_seine_zelle_leer() -> None:
    ohne = replace(LANG, daten=replace(LANG.daten, verlaeufe=[], kollektive=[], regelguete=[]))

    werte = kennwerte([KURZ, ohne])

    assert zeile(werte, "Steifigkeit (Lastzyklus 2)") == [("22’800 N/mm", ""), ("–", "")]
    assert zeile(werte, "Kraft: kleinstes R²") == [("0.9900", ""), ("–", "")]
    assert zeile(kennwerte([ohne, KURZ]), "Kraft: kleinstes R²") == [("–", ""), ("0.9900", "")]
    assert als_tex([ohne, KURZ], [])


def test_hinweise_betonen_nur_was_gegen_den_vergleich_spricht() -> None:
    def betont(*laeufe: Lauf) -> list[str]:
        return [h.text.split(":")[0] for h in hinweise(laeufe) if h.betont]

    anders = lauf("P2-V001", {1: 1.0, 2: 2.0}, version="1.1.0", grenze=Grenzpaar(0.9, 0.1))

    assert betont(KURZ, LANG) == []
    assert betont(KURZ, anders) == [
        "Gerechnet mit verschiedenen Rechenvorschriften",
        "Verschiedene Grenzen der Regelgüte Kraft",
    ]


def test_das_deckblatt_betont_was_anders_ist_als_im_bezug() -> None:
    anders = lauf("P2-V001", {1: 1.0}, pruefling="PL-2", grenze=Grenzpaar(0.9, 0.1))

    betont = {z.was for z in kopfdaten([KURZ, anders]) if z.zellen[1].betont}

    assert betont == {"Prüfling", "Grenze Kraft, R²"}
    assert not any(z.zellen[0].betont for z in kopfdaten([KURZ, anders]))


def test_verschiedene_grenzen_stehen_beim_lauf_und_je_wert_gibt_es_eine_linie() -> None:
    anders = lauf("P2-V001", {1: 1.0}, grenze=Grenzpaar(0.9, 0.1))

    r2, abweichung, *_ = diagramme([KURZ, anders, LANG])

    assert r2.grenzen == [0.9, 0.995]
    assert [r.angabe for r in r2.reihen] == [
        "0.9900, Grenze 0.9950",
        "0.9900, Grenze 0.9000",
        "0.9900, Grenze 0.9950",
    ]
    assert abweichung.grenzen == [10.0]
    assert {r.angabe for r in abweichung.reihen} == {"5.0 %"}


def test_im_anhang_steht_zu_jeder_zeile_der_lauf() -> None:
    (tabelle,) = anhang([KURZ, LANG])

    assert tabelle.kopf == ("Versuch", "Lastzyklus")
    assert list(tabelle.zeilen) == [
        ("P1-V001", 1),
        ("P1-V001", 2),
        ("P1-V002", 1),
        ("P1-V002", 2),
        ("P1-V002", 3),
    ]


def test_die_vorlage_maskiert_namen_und_stammdaten() -> None:
    boese = lauf(r"\end{document}", {1: 1.0}, auftrag=r"\input{x}")

    tex = als_tex([boese, KURZ], [])

    assert tex.count(r"\end{document}") == 1
    assert r"\input{x}" not in tex
    assert "None" not in tex


@pytest.mark.parametrize("auswahl", [[1], [1, 1], [1, 2, 3, 4, 5, 6, 7]])
def test_unpassende_auswahl(auswahl: list[int]) -> None:
    def keine_datenbank() -> None:
        raise AssertionError("Die Auswahl wird vorher geprüft")

    with pytest.raises(ValueError, match=r"Läufe|Lauf"):
        erstelle_vergleich(keine_datenbank, auswahl, "Paul")  # type: ignore[arg-type]


def test_eine_neue_fassung_nennt_jeden_geaenderten_wert_mit_seinem_lauf() -> None:
    alt = inhalt_des_vergleichs([KURZ, LANG])
    neu = inhalt_des_vergleichs([KURZ, lauf("P1-V002", {1: 24_000.0, 2: 21_000.0, 3: 12_000.0})])

    gleich = seit_der_letzten(alt, alt, 1, "2026-12-22T08:00:00+00:00", "Frieda")
    anders = seit_der_letzten(alt, neu, 1, "2026-12-22T08:00:00+00:00", "Frieda")

    assert (gleich.werte_gleich, gleich.werte, gleich.angaben) == (True, [], [])
    assert not anders.werte_gleich
    assert {w.lauf for w in anders.werte} == {"P1-V002"}
    steifigkeit = next(w for w in anders.werte if w.was == "Steifigkeit (Lastzyklus 2)")
    assert (steifigkeit.vorher, steifigkeit.jetzt) == ("21’600 N/mm", "21’000 N/mm")


def test_faellt_eine_zeile_weg_steht_auch_das_unter_den_aenderungen() -> None:
    """Fehlt ein gemeinsamer Lastzyklus, heisst die Zeile anders: alte und neue erscheinen."""
    alt = inhalt_des_vergleichs([KURZ, LANG])
    neu = inhalt_des_vergleichs([lauf("P1-V001", {1: 24_000.0}), LANG])

    werte = seit_der_letzten(alt, neu, 1, "2026-12-22T08:00:00+00:00", "Frieda").werte

    je_zeile = {(w.was, w.lauf): (w.vorher, w.jetzt) for w in werte}
    assert je_zeile["Steifigkeit (Lastzyklus 2)", "P1-V002"] == ("21’600 N/mm", "–")
    assert je_zeile["Steifigkeit (Lastzyklus 1)", "P1-V002"] == ("–", "24’000 N/mm")
