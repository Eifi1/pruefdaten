"""Was die Schnittstelle nach einem kleinen Dauerlauf zeigt. Hier wird nur gelesen."""

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime

import pytest
from mypy_boto3_s3 import S3Client
from umgebungstests.conftest import eigene_sitzungen, eigener_bucket, plattformspeicher
from umgebungstests.welt import LEA, P1, Welt, baue_welt, hole

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle.modelle import Messvorschau

# Alle in einem Prozess: So entsteht die Welt nur einmal
pytestmark = pytest.mark.xdist_group("schnittstelle")


@pytest.fixture(scope="module")
def welt(s3: S3Client, vorlage: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Welt]:
    """Eine Welt für alle Tests dieser Datei. Wer etwas ändert, gehört in eine andere."""
    with eigener_bucket(s3) as bucket, eigene_sitzungen(vorlage) as sitzungen:
        speicher = plattformspeicher(bucket)
        yield baue_welt(Zugriff(sitzungen, speicher), speicher, tmp_path_factory.mktemp("welt"))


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

    # Der Weg reicht die abgelegte Datei durch. Beschrieben ist sie trotzdem, und zwar richtig
    assert Messvorschau.model_validate(vorschau, extra="forbid").kanaele.keys() >= {
        "kraft_ist",
        "weg",
    }
    assert original.content == welt.inhalt[1]
    assert original.headers["x-pruefsumme-sha256"] == hashlib.sha256(welt.inhalt[1]).hexdigest()
    assert 'filename="P1-V001_0001.tdms"' in original.headers["content-disposition"]
    assert erste.status_code == 200
    assert erste.content != welt.inhalt[1]  # die erste Lieferung liegt noch im Speicher
    assert welt.api.get(f"/api/dateien/{welt.fremd}/vorschau", headers=LEA).status_code == 404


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
