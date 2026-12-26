"""Was die Messrechner berichten, wie es in der Schnittstelle ankommt, und der Stand."""

import hashlib
import json
import os
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from umgebungstests.hilfen import Messrechner
from umgebungstests.welt import LEA, P1, VERA, Welt, hole, schluessel

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_simulation.generator import zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus


def test_weg_kennt_den_letzten_kontakt_des_messrechners(welt: Welt) -> None:
    zeichen = {"pruefstand": "P1", "zeit": "2026-12-19T10:00:00+00:00", "wartet_auf_quittung": 0}
    welt.speicher.schreibe("lebenszeichen/P1.json", json.dumps(zeichen).encode())

    zeilen = hole(welt, "/api/dateien")["zeilen"]

    kontakt = {z["pruefstand"]: z["weg"]["letzter_kontakt"] for z in zeilen}
    assert kontakt == {"P1": "2026-12-19T10:00:00Z", "P4": None}  # so, wie er es schrieb
    assert all(z["weg"]["quittiert_am"] for z in zeilen)


def test_weg_traegt_was_der_messrechner_berichtet(welt: Welt) -> None:
    schluessel_ = schluessel(1)
    summe = hashlib.sha256(welt.inhalt[1]).hexdigest()  # die gültige, zweite Fassung
    bericht = {
        "pruefstand": "P1",
        "zeit": "2026-12-19T10:00:00+00:00",
        "ereignisse": [
            {"art": a, "schluessel": schluessel_, "sha256": summe, "am": am, **mehr}
            for a, am, mehr in (
                ("abgeholt", "2026-12-19T10:00:00+00:00", {}),
                ("geloescht", "2026-12-19T11:00:00+00:00", {"grund": "frist"}),
            )
        ],
    }
    welt.speicher.schreibe("berichte/P1/2026/12/19/100000000000.json", json.dumps(bericht).encode())
    verbuche_bericht(welt.zugriff, "berichte/P1/2026/12/19/100000000000.json")

    d = hole(welt, f"/api/dateien/{welt.dateien[1]}")

    t = datetime.fromisoformat
    assert t(d["weg"]["abgeholt_am"]) == t("2026-12-19T10:00:00+00:00")
    assert t(d["weg"]["lokal_geloescht_am"]) == t("2026-12-19T11:00:00+00:00")
    assert d["weg"]["lokal_geloescht_grund"] == "frist"
    erste, zweite = d["fassungen_liste"]
    assert (erste["abgeholt_am"], zweite["abgeholt_am"] is not None) == (None, True)
    p1 = next(r for r in hole(welt, "/api/stand")["messrechner"] if r["pruefstand"] == "P1")
    assert p1["lokal_geloescht"] == 1


def test_stand_zeigt_messrechner_fehler_und_abgleich(welt: Welt, messrechner: Messrechner) -> None:
    dienst = messrechner("P1")
    abgebrochen = schreibe_lastzyklus(P1, 9, dienst.e.ordner, zufall(1, P1, 9), abbruch_nach=2)
    vorgestern = time.time() - 2 * 86400
    os.utime(abgebrochen, (vorgestern, vorgestern))
    dienst.durchlauf()  # hinterlässt Lebenszeichen und meldet die liegen gebliebene Datei

    assert welt.api.post("/api/abgleiche", headers=LEA).status_code == 403
    lauf = welt.api.post("/api/abgleiche", headers=VERA).json()
    s = hole(welt, "/api/stand")

    assert (lauf["wer"], lauf["nachverbucht"]) == ("Vera", 0)
    assert s["dateien"] == {"geprueft": 3, "quarantaene": 1}
    assert (s["rueckstau"], s["fehlgeschlagen"], s["mit_loeschvermerk"]) == (0, [], 0)
    assert hole(welt, "/api/stand/offen") == {"quarantaene": 1, "fehlgeschlagen": 0}
    p1 = next(r for r in s["messrechner"] if r["pruefstand"] == "P1")
    assert p1["letzter_kontakt"] is not None
    assert (p1["lokal_vorhanden"], p1["aufbewahrung_tage"], p1["lokal_geloescht"]) == (0, 14, 0)
    assert (p1["wartet_auf_hochladen"], p1["wartend"]) == (0, [])
    assert p1["freier_platz_byte"] > 0
    p4 = next(r for r in s["messrechner"] if r["pruefstand"] == "P4")
    assert (p4["letzter_kontakt"], p4["freier_platz_byte"], p4["lokal_geloescht"]) == (
        None,
        None,
        0,
    )
    assert [(g["pruefstand"], g["datei"]) for g in s["liegen_geblieben"]] == [
        ("P1", "P1-V001_0009.tdms.tmp")
    ]
    assert {m["art"]: m["zustaendig"] for m in s["meldungen"]} == {
        "quarantaene": "pruefen",
        "liegen_geblieben": "pruefen",
        "messrechner": "verwaltung",  # P4 hat sich nie gemeldet
    }
    assert s["letzter_abgleich"]["id"] == lauf["id"]
    weg = {k: v for k, v in s["weg"].items() if k != "freigegeben_seit"}
    assert weg == {
        "im_speicher": 4,
        "mehrere_fassungen": 1,  # der erste Lastzyklus wurde nachgeliefert
        "quittiert": 4,
        "erkannt": 3,  # die fremde Datei nicht
        "messprogramme": 1,
        "gerechnet": 3,
        "in_untersuchung": 0,
        "sichtbar": 3,
        "abgeholt": 0,
        "lokal_geloescht": 0,
    }
    assert s["weg"]["freigegeben_seit"] is not None
    assert s["belegt_byte"] > sum(len(inhalt) for inhalt in welt.inhalt.values())
    assert (s["installierte_version"], s["version_freigegeben"]) == (VERSION, True)
    assert json.dumps(s)  # alles lässt sich als JSON ausgeben
    assert [p["name"] for p in hole(welt, "/api/pruefstaende")] == ["P1", "P4"]


def test_profillauf_mit_fortschritt_und_regelguete(welt: Welt) -> None:
    alle = hole(welt, "/api/profillaeufe")
    (lauf,) = alle["laeufe"]
    einer = hole(welt, "/api/profillaeufe", versuch_id=lauf["versuch_id"])
    assert (einer["laeufe"], einer["grenzen"]) == ([lauf], alle["grenzen"])
    assert hole(welt, "/api/profillaeufe", versuch_id=lauf["versuch_id"] + 1)["laeufe"] == []

    assert lauf["grenzen"] == [  # nur der Regelkreis, den es an P1 gibt
        {
            "regelkreis": "kraft",
            "r2_mindestens": 0.995,
            "abweichung_hoechstens": 0.1,
            "eigen": False,
        }
    ]
    assert lauf["grenzen"][0] in alle["grenzen"]  # ohne eigene gelten die üblichen
    assert (lauf["versuch"], lauf["pruefstand"], lauf["lastzyklen"]) == ("P1-V001", "P1", 3)
    assert (lauf["letzter_lastzyklus"], lauf["lastzyklen_geplant"]) == (3, P1.lastzyklen)
    assert lauf["takt_s"] == P1.dauer_s + P1.pause_s
    assert lauf["zustand"] == "ruht"  # die Lastzyklen begannen im März
    assert lauf["ueberschreitungen"] == 0

    # Der Messrechner schreibt gerade den vierten Lastzyklus
    jetzt = datetime.now(UTC)
    zeichen: dict[str, Any] = {
        "pruefstand": "P1",
        "zeit": jetzt.isoformat(),
        "laufend": [
            {
                "datei": "P1-V001_0004.tdms.tmp",
                "groesse_byte": len(welt.inhalt[2]) // 2,
                "geaendert": jetzt.isoformat(),
                "regelguete": [
                    {"regelkreis": "kraft", "r2": 0.89, "abweichung_anteil": 0.34, "werte": 5000}
                ],
            }
        ],
    }
    welt.speicher.schreibe("lebenszeichen/P1.json", json.dumps(zeichen).encode())
    # Und der dritte hielt das Soll schlecht
    with welt.zugriff.sitzungen.begin() as sitzung:
        sitzung.execute(
            text(
                "UPDATE kennwerte.fakt_regelguete SET r2 = 0.98 FROM kennwerte.dim_messdatei d "
                "WHERE d.messdatei_key = fakt_regelguete.messdatei_key AND d.buch_id = :datei"
            ),
            {"datei": welt.dateien[3]},
        )

    (lauf,) = hole(welt, "/api/profillaeufe")["laeufe"]
    s = hole(welt, "/api/stand")

    assert lauf["zustand"] == "laeuft"
    assert lauf["laufend"]["datei"] == "P1-V001_0004.tdms.tmp"
    assert 0.4 < lauf["laufend"]["anteil"] < 0.6
    # 16 Lastzyklen fehlen nach dem laufenden noch, je ein Takt
    rest = datetime.fromisoformat(lauf["voraussichtliches_ende"]) - jetzt
    assert abs(rest.total_seconds() - 16 * lauf["takt_s"]) < 5
    assert lauf["ueberschreitungen"] == 1
    (verletzt,) = lauf["juengste_ueberschreitungen"]
    assert (verletzt["datei_id"], verletzt["lastzyklus"]) == (welt.dateien[3], 3)
    assert verletzt["text"] == "kraft: R² 0.9800 unter 0.9950"
    assert [p["versuch"] for p in s["profillaeufe"]] == ["P1-V001"]
    assert {m["art"] for m in s["meldungen"]} >= {"regelguete", "regelguete_laufend"}
    assert lauf["laufend"]["verletzt"] == (
        "kraft: R² 0.8900 unter 0.9950, grösste Abweichung 34.0 % der Amplitude, erlaubt 10.0 %"
    )

    # Seit zwanzig Minuten schreibt der Messrechner nichts mehr in den vierten Lastzyklus
    zeichen["laufend"][0]["geaendert"] = (jetzt - timedelta(minutes=20)).isoformat()
    welt.speicher.schreibe("lebenszeichen/P1.json", json.dumps(zeichen).encode())

    s = hole(welt, "/api/stand")

    assert [p["zustand"] for p in s["profillaeufe"]] == ["stockt"]
    stockt = next(m for m in s["meldungen"] if m["art"] == "profil_stockt")
    assert stockt["text"] == "P1-V001 auf P1 stockt, Lastzyklus 3 von 20"
    assert (stockt["zustaendig"], stockt["verweis"]) == (
        "pruefen",
        f"/versuche/{lauf['versuch_id']}",
    )
