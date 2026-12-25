"""Die Schnittstelle gegen Speicher und Datenbank, nach einem kleinen Dauerlauf mit Störfällen."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from umgebungstests.hilfen import Hochladen, Messrechner, Sitzungen

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import offene, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

P1 = dauerlaeufe(gesamt=20)[0]
PERSONEN = {
    "kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"}), "k-lea"),
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"}), "k-paul"),
    "kennwort-fach-00000000": Person(
        "Frieda", frozenset({"lesen", "fachverantwortung"}), "k-frieda"
    ),
    "kennwort-verwaltung-00": Person("Vera", frozenset({"lesen", "verwaltung"}), "k-vera"),
}
LEA, PAUL, FRIEDA, VERA = ({"Authorization": f"Bearer {k}"} for k in PERSONEN)


def schluessel(nr: int) -> str:
    return f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"


@dataclass
class Welt:
    api: TestClient
    sitzungen: Sitzungen
    speicher: S3Speicher
    dateien: dict[int, int]  # Lastzyklus -> Nummer der Datei
    fremd: int
    inhalt: dict[int, bytes]


@pytest.fixture
def welt(
    sitzungen: Sitzungen,
    speicher: S3Speicher,
    bucket: str,
    lade_hoch: Hochladen,
    tmp_path: Path,
) -> Welt:
    """Drei Lastzyklen von P1, der erste nachgeliefert, dazu eine fremde Datei in der Quarantäne."""
    dateien: dict[int, int] = {}
    inhalt: dict[int, bytes] = {}
    for nr, variante in ((1, 0), (2, 0), (3, 0), (1, 1)):
        pfad = schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr, variante))
        lade_hoch(pfad, schluessel(nr))
        nummer = verbuche(sitzungen, speicher, schluessel(nr)).datei_id
        assert nummer is not None
        dateien[nr], inhalt[nr] = nummer, pfad.read_bytes()
        verarbeite(sitzungen, speicher, nummer)
    ziel = "rohdaten/P4/2026/03/04/log_0001.tdms"
    lade_hoch(schreibe_fremd(tmp_path / "P4", np.random.default_rng(4)), ziel)
    fremd = verbuche(sitzungen, speicher, ziel).datei_id
    assert fremd is not None
    verarbeite_alle(sitzungen, speicher, offene(sitzungen))
    gib_frei(sitzungen, VERSION, "Fachverantwortung")
    api = TestClient(anwendung(sitzungen, speicher, bucket, lokal.verfahren(PERSONEN)))
    return Welt(api, sitzungen, speicher, dateien, fremd, inhalt)


def hole(welt: Welt, weg: str, **wie: Any) -> Any:
    antwort = welt.api.get(weg, headers=LEA, params=wie)
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


def test_dateiliste_mit_filtern(welt: Welt) -> None:
    alle = hole(welt, "/api/dateien")

    assert alle["gesamt"] == 4
    assert {z["status"] for z in alle["zeilen"]} == {"geprueft", "quarantaene"}
    erste = next(z for z in alle["zeilen"] if z["id"] == welt.dateien[1])
    assert (erste["name"], erste["pruefstand"], erste["versuch"], erste["lastzyklus"]) == (
        "P1-V001_0001.tdms",
        "P1",
        "P1-V001",
        1,
    )
    assert erste["fassungen"] == 2
    assert erste["groesse_byte"] == len(welt.inhalt[1])

    assert [z["id"] for z in hole(welt, "/api/dateien", status="quarantaene")["zeilen"]] == [
        welt.fremd
    ]
    assert hole(welt, "/api/dateien", pruefstand="P1")["gesamt"] == 3
    # Mehrere Werte eines Filters: jeder gilt
    assert hole(welt, "/api/dateien", status=["geprueft", "quarantaene"])["gesamt"] == 4
    assert hole(welt, "/api/dateien", pruefstand=["P1", "P4"], status="quarantaene")["gesamt"] == 1
    assert hole(welt, "/api/dateien", suche="_0002")["gesamt"] == 1
    blatt = hole(welt, "/api/dateien", je_seite=3, seite=2)
    assert (blatt["gesamt"], len(blatt["zeilen"])) == (4, 1)


def test_datei_im_einzelnen_zeigt_fassungen_und_verlauf(welt: Welt) -> None:
    d = hole(welt, f"/api/dateien/{welt.dateien[1]}")

    assert d["messprogramm"] == "RigControl"
    assert d["versuch_daten"] == {
        "id": d["versuch_id"],
        "name": "P1-V001",
        "auftrag": "A-2026-017",
        "projekt": "PR-101",
        "pruefling": "PL-4711",
        "lastzyklen_geplant": P1.lastzyklen,
    }
    erste, zweite = d["fassungen_liste"]
    assert (erste["nummer"], erste["gueltig"], zweite["nummer"], zweite["gueltig"]) == (
        1,
        False,
        2,
        True,
    )
    assert zweite["sha256"] == hashlib.sha256(welt.inhalt[1]).hexdigest()
    assert erste["quittiert"]
    assert zweite["quittiert"]
    assert erste["vorschau"]
    assert zweite["vorschau"]
    assert erste["versionen"] == zweite["versionen"] == [VERSION]
    assert [(e["status_neu"], e["grund"]) for e in d["ereignisse"]] == [
        ("eingegangen", "Fassung 1 eingegangen"),
        ("geprueft", f"Kennwerte mit Version {VERSION}"),
        ("eingegangen", "Nachlieferung: Fassung 2 ersetzt Fassung 1"),
        ("geprueft", f"Kennwerte mit Version {VERSION}"),
    ]


def test_weg_der_datei(welt: Welt) -> None:
    """Die Zeiten, aus denen die Oberfläche den Weg zeichnet, für die gültige Fassung."""
    d = hole(welt, f"/api/dateien/{welt.dateien[1]}")
    weg = d["weg"]
    t = datetime.fromisoformat

    erste, zweite = d["fassungen_liste"]
    assert t(erste["hochgeladen_am"]) < t(zweite["hochgeladen_am"]) <= t(zweite["eingegangen_am"])
    assert t(weg["quittiert_am"]) >= t(zweite["eingegangen_am"])
    assert (weg["gerechnet_mit"], weg["freigegeben_mit"], weg["freigegeben_von"]) == (
        VERSION,
        VERSION,
        "Fachverantwortung",
    )
    # Freigegeben wurde nach dem Rechnen: Seit der Freigabe sieht das Labor die Werte
    assert t(weg["gerechnet_am"]) < t(weg["sichtbar_seit"])
    assert weg["letzter_kontakt"] is None  # ohne Lebenszeichen

    assert [(u["fassung"], u["ergebnis"]) for u in d["untersuchungen"]] == [
        (1, "geprueft"),
        (2, "geprueft"),
    ]
    lauf = weg["untersuchung"]
    assert (lauf["fassung"], lauf["ergebnis"], lauf["schritt"]) == (2, "geprueft", None)
    assert t(lauf["erkannt_am"]) <= t(lauf["vereinheitlicht_am"]) <= t(lauf["gerechnet_am"])

    fremd = hole(welt, f"/api/dateien/{welt.fremd}")["weg"]
    assert fremd["quittiert_am"] is not None
    assert (fremd["gerechnet_am"], fremd["sichtbar_seit"]) == (None, None)
    assert (fremd["untersuchung"]["ergebnis"], fremd["untersuchung"]["schritt"]) == (
        "quarantaene",
        "erkennen",
    )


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
    verbuche_bericht(welt.sitzungen, welt.speicher, "berichte/P1/2026/12/19/100000000000.json")

    d = hole(welt, f"/api/dateien/{welt.dateien[1]}")

    t = datetime.fromisoformat
    assert t(d["weg"]["abgeholt_am"]) == t("2026-12-19T10:00:00+00:00")
    assert t(d["weg"]["lokal_geloescht_am"]) == t("2026-12-19T11:00:00+00:00")
    assert d["weg"]["lokal_geloescht_grund"] == "frist"
    erste, zweite = d["fassungen_liste"]
    assert (erste["abgeholt_am"], zweite["abgeholt_am"] is not None) == (None, True)
    p1 = next(r for r in hole(welt, "/api/stand")["messrechner"] if r["pruefstand"] == "P1")
    assert p1["lokal_geloescht"] == 1


def test_kennwerte_mit_herkunft(welt: Welt) -> None:
    k = hole(welt, f"/api/dateien/{welt.dateien[2]}/kennwerte")

    assert k["herkunft"]["fassung"] == 1
    assert k["herkunft"]["version"] == VERSION
    assert k["herkunft"]["sha256"] == hashlib.sha256(welt.inhalt[2]).hexdigest()
    assert k["herkunft"]["sichtbar"]
    assert [kanal["signal"] for kanal in k["kanaele"]] == [
        "kraft_soll",
        "kraft_ist",
        "weg",
        "geschwindigkeit",
        "temperatur",
        "leistung",
    ]
    ist = k["kanaele"][1]
    assert ist["maximum"] == pytest.approx(P1.lastamplitude_n, rel=0.02)
    assert ist["zusatz"]["hauptfrequenz"] == {
        "wert": pytest.approx(P1.frequenz_hz),
        "einheit": "Hz",
    }
    assert k["datei"]["anzahl_schwingspiele"] == 40
    assert k["regelguete"][0]["regelkreis"] == "kraft"
    assert k["gerechnet"] == [{"fassung": 1, "version": VERSION, "freigegeben": True}]


def test_alte_fassung_bleibt_abrufbar_gilt_aber_nicht(welt: Welt) -> None:
    datei = welt.dateien[1]
    gueltig = hole(welt, f"/api/dateien/{datei}/kennwerte")
    alt = hole(welt, f"/api/dateien/{datei}/kennwerte", fassung=1)

    assert (gueltig["herkunft"]["fassung"], gueltig["herkunft"]["sichtbar"]) == (2, True)
    assert (alt["herkunft"]["fassung"], alt["herkunft"]["sichtbar"]) == (1, False)
    assert alt["kanaele"][1]["maximum"] != gueltig["kanaele"][1]["maximum"]
    assert [g["fassung"] for g in gueltig["gerechnet"]] == [2, 1]
    assert (
        welt.api.get(f"/api/dateien/{datei}/kennwerte?version=9.9.9", headers=LEA).status_code
        == 404
    )


def test_kollektiv_der_datei_und_des_versuchs(welt: Welt) -> None:
    einzeln = hole(welt, f"/api/dateien/{welt.dateien[2]}/kollektiv")
    versuch = hole(welt, f"/api/dateien/{welt.dateien[2]}")["versuch_id"]
    gesamt = hole(welt, f"/api/versuche/{versuch}/kollektiv")

    assert (einzeln["signal"], einzeln["einheit"], einzeln["summe"]) == ("kraft_ist", "N", 40)
    assert len(einzeln["klassen"]) == 21
    mitte = {k["nummer"]: (k["untergrenze"] + k["obergrenze"]) / 2 for k in einzeln["klassen"]}
    assert {abs(mitte[z["nach"]] - mitte[z["von"]]) for z in einzeln["zellen"]} == {12000.0}
    # Drei Lastzyklen zusammengezählt, vom nachgelieferten nur die gültige Fassung
    assert (gesamt["summe"], gesamt["messdateien"]) == (120, 3)
    assert hole(welt, f"/api/versuche/{versuch}/kollektiv", signal="kraft_soll")["summe"] == 120


def test_verlauf_ueber_den_dauerlauf(welt: Welt) -> None:
    versuch = hole(welt, "/api/versuche")[0]

    assert (versuch["name"], versuch["pruefstand"], versuch["dateien"], versuch["geprueft"]) == (
        "P1-V001",
        "P1",
        3,
        3,
    )
    v = hole(welt, f"/api/versuche/{versuch['id']}/verlauf")
    assert [p["lastzyklus"] for p in v["punkte"]] == [1, 2, 3]
    assert [p["fassung"] for p in v["punkte"]] == [2, 1, 1]
    groessen = {g["schluessel"]: g for g in v["groessen"]}
    assert groessen["datei.steifigkeit_n_je_mm"]["einheit"] == "N/mm"
    assert groessen["kraft_ist.hauptfrequenz"]["einheit"] == "Hz"
    assert groessen["regelguete.kraft.rmse"]["einheit"] == "N"
    steifigkeit = [p["werte"]["datei.steifigkeit_n_je_mm"] for p in v["punkte"]]
    assert steifigkeit[0] > steifigkeit[1] > steifigkeit[2]  # der Prüfling altert
    assert all(set(groessen) >= set(p["werte"]) for p in v["punkte"])


def test_vorschau_und_originaldatei(welt: Welt) -> None:
    datei = welt.dateien[1]
    vorschau = hole(welt, f"/api/dateien/{datei}/vorschau")
    original = welt.api.get(f"/api/dateien/{datei}/original", headers=LEA)
    erste = welt.api.get(f"/api/dateien/{datei}/original?fassung=1", headers=LEA)

    assert set(vorschau["kanaele"]) >= {"kraft_ist", "weg"}
    assert original.content == welt.inhalt[1]
    assert original.headers["x-pruefsumme-sha256"] == hashlib.sha256(welt.inhalt[1]).hexdigest()
    assert 'filename="P1-V001_0001.tdms"' in original.headers["content-disposition"]
    assert erste.status_code == 200
    assert erste.content != welt.inhalt[1]  # die erste Lieferung liegt noch im Speicher
    assert welt.api.get(f"/api/dateien/{welt.fremd}/vorschau", headers=LEA).status_code == 404


def test_quarantaene_neu_anstossen(welt: Welt) -> None:
    weg = f"/api/dateien/{welt.fremd}/anstoss"
    assert welt.api.post(weg, headers=LEA).status_code == 403
    assert welt.api.post(f"/api/dateien/{welt.dateien[2]}/anstoss", headers=PAUL).status_code == 409

    antwort = welt.api.post(weg, headers=PAUL)

    assert antwort.status_code == 200
    d = antwort.json()
    assert (d["status"], d["quarantaene_grund"]) == ("eingegangen", None)
    letztes = d["ereignisse"][-1]
    assert (letztes["status_alt"], letztes["status_neu"], letztes["grund"], letztes["wer"]) == (
        "quarantaene",
        "eingegangen",
        "Erneut angestossen",
        "Paul",
    )
    assert offene(welt.sitzungen) == [welt.fremd]


def test_rechenvorschriften_und_freigabe(welt: Welt) -> None:
    datei = welt.dateien[3]
    verarbeite(welt.sitzungen, welt.speicher, datei, version="9.0.0")  # neu, nicht freigegeben

    stand = hole(welt, "/api/rechenvorschriften")
    assert (stand["installiert"], stand["geprueft"], stand["nicht_nachgerechnet"]) == (
        VERSION,
        3,
        0,
    )
    neu, alt = stand["versionen"]
    assert (neu["version"], neu["freigegeben_am"], neu["dateien"]) == ("9.0.0", None, 1)
    assert (alt["version"], alt["installiert"], alt["dateien"]) == (VERSION, True, 3)
    assert alt["freigegeben_von"] == "Fachverantwortung"
    # Der Quelltext liegt bei der Version, mit der gerechnet wurde. 9.0.0 ist hier nur ein
    # Name für dieselbe Fachlogik, ihr Text wurde darum nicht abgelegt.
    assert (alt["quelltext"], neu["quelltext"]) == (True, False)
    quelle = hole(welt, f"/api/rechenvorschriften/{VERSION}/quelltext")
    assert (quelle["herkunft"], quelle["abgelegt_am"] is not None) == ("abgelegt", True)
    assert quelle["weicht_ab"] is False
    stelle = next(s for s in quelle["stellen"] if s["kennwert"] == "regelguete")
    text = next(d["inhalt"] for d in quelle["dateien"] if d["name"] == stelle["datei"])
    assert text.splitlines()[stelle["von"] - 1].startswith("def regelguete(")
    nicht = welt.api.get("/api/rechenvorschriften/9.0.0/quelltext", headers=LEA)
    assert nicht.status_code == 404
    # Vor der Freigabe sieht das Labor die alte Version, die neue lässt sich daneben ansehen
    assert hole(welt, f"/api/dateien/{datei}/kennwerte")["herkunft"]["version"] == VERSION
    vorab = hole(welt, f"/api/dateien/{datei}/kennwerte", version="9.0.0")["herkunft"]
    assert (vorab["sichtbar"], vorab["freigegeben_am"]) == (False, None)

    weg = "/api/rechenvorschriften/9.0.0/freigabe"
    assert welt.api.post(weg, json={}, headers=PAUL).status_code == 403
    assert (
        welt.api.post("/api/rechenvorschriften/7.7.7/freigabe", json={}, headers=FRIEDA).status_code
        == 404
    )
    antwort = welt.api.post(weg, json={"bemerkung": "Hysterese angepasst"}, headers=FRIEDA)

    assert antwort.status_code == 200
    freigegeben = antwort.json()["versionen"][0]
    assert (freigegeben["freigegeben_von"], freigegeben["bemerkung"]) == (
        "Frieda",
        "Hysterese angepasst",
    )
    assert welt.api.post(weg, json={}, headers=FRIEDA).status_code == 409
    jetzt = hole(welt, f"/api/dateien/{datei}/kennwerte")["herkunft"]
    assert (jetzt["version"], jetzt["sichtbar"]) == ("9.0.0", True)


def test_stand_zeigt_messrechner_fehler_und_abgleich(welt: Welt, messrechner: Messrechner) -> None:
    dienst = messrechner("P1")
    abgebrochen = schreibe_lastzyklus(P1, 9, dienst.e.ordner, zufall(1, P1, 9), abbruch_nach=2)
    import os
    import time

    vorgestern = time.time() - 2 * 86400
    os.utime(abgebrochen, (vorgestern, vorgestern))
    dienst.durchlauf()  # hinterlässt Lebenszeichen und meldet die liegen gebliebene Datei

    assert welt.api.post("/api/abgleiche", headers=LEA).status_code == 403
    lauf = welt.api.post("/api/abgleiche", headers=VERA).json()
    s = hole(welt, "/api/stand")

    assert (lauf["wer"], lauf["nachverbucht"]) == ("Vera", 0)
    assert s["dateien"] == {"geprueft": 3, "quarantaene": 1}
    assert (s["rueckstau"], s["fehlgeschlagen"], s["mit_loeschvermerk"]) == (0, [], 0)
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
    with welt.sitzungen.begin() as sitzung:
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


# --- Pflege in der Oberfläche -------------------------------------------------------------


def test_stammdaten_des_versuchs_berichtigen(welt: Welt) -> None:
    versuch_id = hole(welt, f"/api/dateien/{welt.dateien[1]}")["versuch_id"]
    angaben = {"auftrag": "A-2026-099", "lastzyklen_geplant": 40}

    assert (
        welt.api.patch(f"/api/versuche/{versuch_id}", json=angaben, headers=LEA).status_code == 403
    )
    antwort = welt.api.patch(f"/api/versuche/{versuch_id}", json=angaben, headers=PAUL)

    assert antwort.status_code == 200, antwort.text
    v = antwort.json()
    assert (v["auftrag"], v["projekt"], v["lastzyklen_geplant"]) == ("A-2026-099", "PR-101", 40)
    aenderungen = hole(welt, f"/api/versuche/{versuch_id}/aenderungen")
    assert [(a["wer"], a["feld"], a["alt"], a["neu"]) for a in aenderungen] == [
        ("Paul", "lastzyklen_geplant", str(P1.lastzyklen), "40"),
        ("Paul", "auftrag", "A-2026-017", "A-2026-099"),
    ]
    with welt.sitzungen() as sitzung:  # die Sicht des Labors folgt sofort
        auftraege = set(sitzung.scalars(text("SELECT auftrag FROM kennwerte.dim_versuch")))
    assert auftraege == {"A-2026-099"}
    # Dasselbe noch einmal ändert nichts
    welt.api.patch(f"/api/versuche/{versuch_id}", json=angaben, headers=PAUL)
    assert len(hole(welt, f"/api/versuche/{versuch_id}/aenderungen")) == 2


def test_eigene_grenzen_je_versuch(welt: Welt) -> None:
    versuch_id = hole(welt, f"/api/dateien/{welt.dateien[1]}")["versuch_id"]
    streng = {"r2_mindestens": 0.9999, "abweichung_hoechstens": 0.01}
    weg = f"/api/versuche/{versuch_id}/grenzen/kraft"

    assert welt.api.put(weg, json=streng, headers=PAUL).status_code == 403
    assert welt.api.put(weg, json=streng, headers=FRIEDA).status_code == 200
    (lauf,) = hole(welt, "/api/profillaeufe")["laeufe"]

    assert lauf["grenzen"] == [{"regelkreis": "kraft", **streng, "eigen": True}]
    assert lauf["ueberschreitungen"] == 3  # mit so strengen Grenzen reisst jeder Lastzyklus

    assert welt.api.delete(weg, headers=FRIEDA).status_code == 200
    (lauf,) = hole(welt, "/api/profillaeufe")["laeufe"]
    assert (lauf["grenzen"][0]["eigen"], lauf["ueberschreitungen"]) == (False, 0)
    felder = [a["feld"] for a in hole(welt, f"/api/versuche/{versuch_id}/aenderungen")]
    assert felder.count("Grenze kraft: R² mindestens") == 2
    assert (
        welt.api.put(
            f"/api/versuche/{versuch_id}/grenzen/strom", json=streng, headers=FRIEDA
        ).status_code
        == 404
    )


def test_die_ganze_quarantaene_neu_anstossen(welt: Welt) -> None:
    assert welt.api.post("/api/quarantaene/anstoss", headers=LEA).status_code == 403

    antwort = welt.api.post("/api/quarantaene/anstoss", headers=PAUL)

    assert antwort.json() == {"dateien": [welt.fremd]}
    d = hole(welt, f"/api/dateien/{welt.fremd}")
    assert d["status"] == "eingegangen"
    assert d["ereignisse"][-1]["grund"] == "Mit der ganzen Quarantäne neu angestossen"


def test_eine_geloeschte_datei_zurueckholen(welt: Welt) -> None:
    ziel = schluessel(2)
    welt.speicher.s3.delete_object(Bucket=welt.speicher.bucket, Key=ziel)  # nur ein Löschvermerk
    welt.api.post("/api/abgleiche", headers=VERA)
    d = hole(welt, f"/api/dateien/{welt.dateien[2]}")
    assert (d["geloescht"], d["zurueckholbar"]) == (True, True)

    assert (
        welt.api.post(f"/api/dateien/{welt.dateien[2]}/zurueckholen", headers=PAUL).status_code
        == 403
    )
    antwort = welt.api.post(f"/api/dateien/{welt.dateien[2]}/zurueckholen", headers=VERA)

    assert antwort.status_code == 200, antwort.text
    assert (antwort.json()["geloescht"], antwort.json()["zurueckholbar"]) == (False, False)
    assert antwort.json()["ereignisse"][-1]["grund"] == "Wieder im Speicher"
    assert welt.speicher.lies(ziel) == welt.inhalt[2]
    nochmal = welt.api.post(f"/api/dateien/{welt.dateien[2]}/zurueckholen", headers=VERA)
    assert (nochmal.status_code, nochmal.json()["detail"]) == (409, "Die Datei liegt im Speicher")


def test_die_plattform_legt_die_vorgabe_zum_mitlesen_ab(welt: Welt) -> None:
    """Nach dem Verarbeiten weiss der Messrechner, welche Kanäle Soll und Ist sind."""
    roh = welt.speicher.lies("vorgaben/P1.json")

    assert roh is not None
    assert json.loads(roh) == {
        "pruefstand": "P1",
        "messprogramm": "RigControl",
        "gruppe": "Messung",
        "regelkreise": [{"name": "kraft", "soll": "Kraft_Soll_N", "ist": "Kraft_Ist_N"}],
    }
    assert welt.speicher.lies("vorgaben/P4.json") is None  # fremdes Programm, nichts zu lesen


def test_regeln_zeigen_was_gilt(welt: Welt) -> None:
    """Die Regeln stehen mit Fassung und Freigabe in der Datenbank."""
    regeln = hole(welt, "/api/regeln")

    namen = [p["name"] for p in regeln["messprogramme"]]
    assert {"RigControl", "TestSuite", "DuraLab"} <= set(namen)
    for p in regeln["messprogramme"]:
        assert p["herkunft"]["fassung"] >= 1
        assert p["herkunft"]["freigegeben_am"] is not None
    assert {"messgroesse": "Kraft", "einheit": "kN", "faktor": 1000.0, "versatz": 0.0} in regeln[
        "umrechnungen"
    ]
    assert regeln["klassierungen"][0]["klassenbreite"] == 1000.0


def test_regeln_vorschlagen_und_freigeben(welt: Welt) -> None:
    """Prüfen schlägt vor, Fachverantwortung gibt frei. Lesen darf beides nicht."""
    weg = "/api/regeln/vorschlaege"
    vorschlag = {
        "messprogramm": "RigControl",
        "pruefstand": "P1",
        "ausnahme": {"feste_einheiten": {"Kraft_Ist_N": "kN"}},
        "bemerkung": "Neuer Aufnehmer",
    }
    assert welt.api.post(weg, json=vorschlag, headers=LEA).status_code == 403
    ungueltig = welt.api.post(
        weg,
        json={**vorschlag, "ausnahme": {"feste_einheiten": {"Kraft_Ist_N": "kp"}}},
        headers=PAUL,
    )
    assert ungueltig.status_code == 422
    assert "kennt die Einheit «kp» nicht" in ungueltig.json()["detail"]

    antwort = welt.api.post(weg, json=vorschlag, headers=PAUL)

    assert antwort.status_code == 200
    regel = antwort.json()
    assert (regel["stand"], regel["fassung"], regel["vorgeschlagen_von"]) == (
        "vorschlag",
        1,
        "Paul",
    )
    assert hole(welt, "/api/regeln")["vorschlaege"][0]["id"] == regel["id"]
    vorschau = hole(welt, f"{weg}/{regel['id']}/vorschau")
    assert vorschau["dateien"]
    assert all(d["pruefstand"] == "P1" for d in vorschau["dateien"])
    freigabe = f"{weg}/{regel['id']}/freigabe"
    assert welt.api.post(freigabe, json={}, headers=PAUL).status_code == 403

    frei = welt.api.post(freigabe, json={}, headers=FRIEDA).json()

    assert frei["regel"]["stand"] == "freigegeben"
    assert frei["angestossen"] >= 1
    rig = next(p for p in hole(welt, "/api/regeln")["messprogramme"] if p["name"] == "RigControl")
    (ausnahme,) = rig["ausnahmen"]
    assert (ausnahme["pruefstand"], ausnahme["feste_einheiten"]) == ("P1", {"Kraft_Ist_N": "kN"})
    assert ausnahme["herkunft"]["freigegeben_von"] == "Frieda"
    fassungen = hole(welt, "/api/regeln/fassungen", messprogramm="RigControl", pruefstand="P1")
    assert [f["stand"] for f in fassungen] == ["freigegeben"]
    assert welt.api.post(freigabe, json={}, headers=FRIEDA).status_code == 409
