"""Betrieb: Entscheid über einen abgebrochenen Lauf, Meldungen, Wiederaufbau aus dem Speicher."""

import json
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient
from infra.testdatenbank import neue_datenbank
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker
from umgebungstests.hilfen import Hochladen, Messrechner, Sitzungen, datei, ereignisse

from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_datenbank.modelle import FaktKennwertKanal, Fassung
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import schluessel_vorschau
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import offene, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import abgleich, verbuche
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

P1 = dauerlaeufe(gesamt=20)[0]
PERSONEN = {
    "kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"}), "k-lea"),
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"}), "k-paul"),
}
LEA, PAUL = ({"Authorization": f"Bearer {k}"} for k in PERSONEN)
ABGEBROCHEN = "P1-V001_0003.tdms.tmp"


@pytest.fixture
def api(sitzungen: Sitzungen, speicher: S3Speicher, bucket: str) -> TestClient:
    return TestClient(anwendung(sitzungen, speicher, bucket, lokal.verfahren(PERSONEN)))


def stand(api: TestClient) -> Any:
    return api.get("/api/stand", headers=LEA).json()


def test_abgebrochener_lauf_vom_melden_bis_zum_entscheid(
    api: TestClient,
    sitzungen: Sitzungen,
    speicher: S3Speicher,
    s3: S3Client,
    bucket: str,
    messrechner: Messrechner,
) -> None:
    dienst = messrechner("P1")
    lokal = schreibe_lastzyklus(P1, 3, dienst.e.ordner, zufall(1, P1, 3), abbruch_nach=2)
    vorgestern = time.time() - 2 * 86400
    os.utime(lokal, (vorgestern, vorgestern))

    # 1. Der Übergabedienst meldet die liegen gebliebene Datei, das Labor sieht sie
    assert dienst.durchlauf().gemeldet == [ABGEBROCHEN]
    (gemeldet,) = stand(api)["liegen_geblieben"]
    assert (gemeldet["pruefstand"], gemeldet["datei"], gemeldet["entscheid"]) == (
        "P1",
        ABGEBROCHEN,
        None,
    )
    meldung = next(m for m in stand(api)["meldungen"] if m["art"] == "liegen_geblieben")
    assert meldung["zustaendig"] == "pruefen"

    # 2. Das Labor entscheidet: als abgebrochen übergeben
    entscheid = {"pruefstand": "P1", "datei": ABGEBROCHEN, "entscheid": "uebergeben"}
    assert (
        api.post("/api/liegen-geblieben/entscheid", json=entscheid, headers=LEA).status_code == 403
    )
    antwort = api.post("/api/liegen-geblieben/entscheid", json=entscheid, headers=PAUL)
    assert antwort.status_code == 200
    assert (antwort.json()[0]["entscheid"], antwort.json()[0]["entschieden_von"]) == (
        "uebergeben",
        "Paul",
    )
    # entschieden, aber noch nicht ausgeführt: keine offene Meldung mehr, die Zeile bleibt
    assert [m for m in stand(api)["meldungen"] if m["art"] == "liegen_geblieben"] == []
    assert len(stand(api)["liegen_geblieben"]) == 1

    # 3. Der Übergabedienst führt den Entscheid aus
    assert dienst.durchlauf().entschieden == {ABGEBROCHEN: "uebergeben"}
    assert stand(api)["liegen_geblieben"] == []
    (schluessel,) = speicher.bestand("rohdaten/")
    assert schluessel.endswith("/P1-V001_0003.tdms")

    # 4. Die Plattform verbucht und ordnet zu, rechnet aber keine Kennwerte
    nummer = verbuche(sitzungen, speicher, schluessel).datei_id
    assert nummer is not None
    with sitzungen() as sitzung:
        assert sitzung.scalars(select(Fassung.abgebrochen)).one() is True
    assert verarbeite(sitzungen, speicher, nummer) == "abgebrochen"
    gebucht = datei(sitzungen, schluessel)
    assert (gebucht.status, gebucht.lastzyklus, gebucht.versuch_id is not None) == (
        "abgebrochen",
        3,
        True,
    )
    assert ereignisse(sitzungen)[-1] == (
        "eingegangen",
        "abgebrochen",
        "Als abgebrochen übergeben, keine Kennwerte",
    )
    with sitzungen() as sitzung:
        assert sitzung.scalars(select(func.count()).select_from(FaktKennwertKanal)).one() == 0
    assert offene(sitzungen) == []
    # Ansehen lässt sich der halbe Lauf trotzdem
    vorschau = json.loads(
        s3.get_object(Bucket=bucket, Key=schluessel_vorschau(schluessel, 1))["Body"].read()
    )
    assert len(vorschau["kanaele"]["kraft_ist"]["minimum"]) > 0
    assert (
        api.get("/api/dateien", params={"status": "abgebrochen"}, headers=LEA).json()["gesamt"] == 1
    )

    # 5. Quittiert wird wie bei jeder Datei, gelöscht erst nach der Frist
    assert dienst.durchlauf().bestaetigt == [ABGEBROCHEN]
    assert lokal.exists()


def test_verwerfen_laesst_nichts_im_speicher(
    api: TestClient, speicher: S3Speicher, messrechner: Messrechner
) -> None:
    dienst = messrechner("P1")
    lokal = schreibe_lastzyklus(P1, 3, dienst.e.ordner, zufall(1, P1, 3), abbruch_nach=2)
    vorgestern = time.time() - 2 * 86400
    os.utime(lokal, (vorgestern, vorgestern))
    dienst.durchlauf()

    entscheid = {"pruefstand": "P1", "datei": ABGEBROCHEN, "entscheid": "verwerfen"}
    assert (
        api.post("/api/liegen-geblieben/entscheid", json=entscheid, headers=PAUL).status_code == 200
    )
    assert dienst.durchlauf().entschieden == {ABGEBROCHEN: "verwerfen"}

    assert not lokal.exists()
    assert speicher.bestand("rohdaten/") == {}
    assert stand(api)["liegen_geblieben"] == []
    # Über dieselbe Datei lässt sich nicht noch einmal entscheiden
    assert (
        api.post("/api/liegen-geblieben/entscheid", json=entscheid, headers=PAUL).status_code == 404
    )


def test_meldungen_gehen_an_die_zustaendige_rolle_und_an_die_ueberwachung(
    api: TestClient,
    sitzungen: Sitzungen,
    speicher: S3Speicher,
    s3: S3Client,
    bucket: str,
    lade_hoch: Hochladen,
    tmp_path: Path,
) -> None:
    gut = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"
    lade_hoch(schreibe_lastzyklus(P1, 1, tmp_path, zufall(1, P1, 1)), gut)
    s3.put_object(Bucket=bucket, Key="rohdaten/P1/2026/03/04/notiz.tdms", Body=b"keine Messdatei")
    abgleich(sitzungen, speicher)
    verarbeite_alle(sitzungen, speicher, offene(sitzungen))
    s3.delete_object(Bucket=bucket, Key=gut)  # jemand löscht eine verbuchte Datei
    abgleich(sitzungen, speicher)

    meldungen = {m["art"]: m for m in stand(api)["meldungen"]}

    assert meldungen["quarantaene"]["zustaendig"] == "pruefen"
    assert meldungen["quarantaene"]["text"].startswith("notiz.tdms: Die Datei lässt sich nicht")
    assert meldungen["fehlt_im_speicher"]["zustaendig"] == "verwaltung"
    assert meldungen["messrechner"]["text"] == "Der Messrechner von P1 meldet sich nicht"
    assert "abgleich" not in meldungen  # der ist eben gelaufen

    zahlen = api.get("/api/ueberwachung", headers=LEA).json()
    assert (zahlen["quarantaene"], zahlen["fehlt_im_speicher"], zahlen["rueckstau"]) == (1, 1, 0)
    assert (zahlen["messrechner"], zahlen["messrechner_ohne_kontakt"]) == (1, 1)
    assert zahlen["letzter_abgleich_s"] < 60
    assert zahlen["installierte_version_freigegeben"] is False


def test_fehlender_abgleich_wird_erst_nach_einer_stunde_gemeldet(
    api: TestClient, sitzungen: Sitzungen, speicher: S3Speicher, s3: S3Client, bucket: str
) -> None:
    """Die Steuerung gleicht alle 15 Minuten ab. Bleibt das aus, steht sie vermutlich."""
    ziel = "rohdaten/P1/2026/03/04/notiz.tdms"
    s3.put_object(Bucket=bucket, Key=ziel, Body=b"keine Messdatei")
    verbuche(sitzungen, speicher, ziel)

    assert "abgleich" not in {m["art"] for m in stand(api)["meldungen"]}  # eben erst aufgesetzt

    with sitzungen.begin() as sitzung:
        sitzung.execute(text("UPDATE buch.datei SET eingegangen_am = now() - interval '2 hours'"))

    meldung = next(m for m in stand(api)["meldungen"] if m["art"] == "abgleich")
    assert meldung["zustaendig"] == "verwaltung"


def test_kennwerte_lassen_sich_aus_dem_speicher_neu_aufbauen(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    """Die Datenbank ist verloren, der Speicher ist da: Abgleich und Auswertung bauen neu auf."""
    for nr, variante in ((1, 0), (2, 0), (1, 1)):  # der erste Lastzyklus wird nachgeliefert
        ziel = f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr, variante)), ziel)
        verbuche(sitzungen, speicher, ziel)
    verarbeite_alle(sitzungen, speicher, offene(sitzungen))
    gib_frei(sitzungen, VERSION, "Fachverantwortung")
    abfrage = text(
        "SELECT lastzyklus, signal, kennwert, wert, fassung FROM kennwerte.sicht_kennwerte "
        "ORDER BY lastzyklus, signal, kennwert"
    )
    with sitzungen() as sitzung:
        vorher = [tuple(z) for z in sitzung.execute(abfrage)]
    assert len(vorher) > 30

    with neue_datenbank() as ziel:
        auf_stand(ziel)
        motor = create_engine(ziel)
        neu = sessionmaker(motor, expire_on_commit=False)

        bericht = abgleich(neu, speicher, wer="wiederaufbau")
        verarbeite_alle(neu, speicher, offene(neu))
        gib_frei(neu, VERSION, "Fachverantwortung")

        assert len(bericht.nachverbucht) == 2
        with neu() as sitzung:
            nachher = [tuple(z) for z in sitzung.execute(abfrage)]
            fassungen = sorted(sitzung.scalars(select(Fassung.nummer)))
        motor.dispose()
    # Dieselben Kennwerte, und die Nachlieferung ist wieder die zweite Fassung
    assert nachher == vorher
    assert fassungen == [1, 1, 2]
