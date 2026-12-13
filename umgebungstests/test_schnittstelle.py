"""Die Schnittstelle gegen Speicher und Datenbank, nach einem kleinen Dauerlauf mit Störfällen."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from umgebungstests.hilfen import Hochladen, Messrechner, Sitzungen

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import offene, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

P1 = dauerlaeufe(gesamt=20)[0]
PERSONEN = {
    "kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"})),
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"})),
    "kennwort-fach-00000000": Person("Frieda", frozenset({"lesen", "fachverantwortung"})),
    "kennwort-verwaltung-00": Person("Vera", frozenset({"lesen", "verwaltung"})),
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
    api = TestClient(anwendung(sitzungen, speicher, bucket, PERSONEN))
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
    assert next(r for r in s["messrechner"] if r["pruefstand"] == "P4")["letzter_kontakt"] is None
    assert [(g["pruefstand"], g["datei"]) for g in s["liegen_geblieben"]] == [
        ("P1", "P1-V001_0009.tdms.tmp")
    ]
    assert {m["art"]: m["zustaendig"] for m in s["meldungen"]} == {
        "quarantaene": "pruefen",
        "liegen_geblieben": "pruefen",
        "messrechner": "verwaltung",  # P4 hat sich nie gemeldet
    }
    assert s["letzter_abgleich"]["id"] == lauf["id"]
    assert s["belegt_byte"] > sum(len(inhalt) for inhalt in welt.inhalt.values())
    assert (s["installierte_version"], s["version_freigegeben"]) == (VERSION, True)
    assert json.dumps(s)  # alles lässt sich als JSON ausgeben
    assert [p["name"] for p in hole(welt, "/api/pruefstaende")] == ["P1", "P4"]
