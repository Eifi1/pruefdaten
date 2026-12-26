"""Was sich über die Schnittstelle auslösen und ändern lässt, und wer es darf."""

from sqlalchemy import text
from umgebungstests.welt import FRIEDA, LEA, P1, PAUL, VERA, Welt, hole, schluessel

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.verarbeiten import offene, verarbeite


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
    assert offene(welt.zugriff.sitzungen) == [welt.fremd]


def test_rechenvorschriften_und_freigabe(welt: Welt) -> None:
    datei = welt.dateien[3]
    verarbeite(welt.zugriff, datei, version="9.0.0")  # neu, nicht freigegeben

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
    with welt.zugriff.sitzungen() as sitzung:  # die Sicht des Labors folgt sofort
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
