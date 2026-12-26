"""Der Übergabedienst gegen den echten Objektspeicher, beschickt vom simulierten Prüfstand."""

import hashlib
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from botocore.exceptions import ClientError

from pruefdaten_agent import schluessel_quittung
from pruefdaten_agent.dienst import Uebergabe, sha256
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

P1 = dauerlaeufe(gesamt=20)[0]
EMPFAENGER = os.environ.get("EREIGNIS_EMPFAENGER", "http://localhost:9010")


def fassungen(s3: S3Client, bucket: str, vorsatz: str = "rohdaten/") -> dict[str, int]:
    """Je Schlüssel die Zahl der Fassungen im Speicher."""
    gezaehlt: dict[str, int] = {}
    for seite in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=vorsatz):
        for eintrag in seite.get("Versions", []):
            gezaehlt[eintrag["Key"]] = gezaehlt.get(eintrag["Key"], 0) + 1
    return gezaehlt


def gemeldete_schluessel(bucket: str) -> set[str]:
    with urllib.request.urlopen(f"{EMPFAENGER}/ereignisse", timeout=5) as antwort:
        meldungen: list[dict[str, Any]] = json.load(antwort)
    return {
        urllib.parse.unquote(eintrag["s3"]["object"]["key"])
        for meldung in meldungen
        for eintrag in meldung.get("Records", [])
        if eintrag["s3"]["bucket"]["name"] == bucket
    }


def test_eine_wachsende_datei_kommt_nie_in_den_speicher(
    dienst: Uebergabe, s3: S3Client, bucket: str
) -> None:
    """Der Prüfstand schreibt drei Lastzyklen langsam, der Dienst sieht jede beim Wachsen."""
    ordner = dienst.e.ordner
    durchlaeufe = pausen = 0

    def bis_der_dienst_hingesehen_hat() -> None:
        """Einer kann beim Beginn der Pause schon laufen, der nächste liegt ganz in ihr."""
        nonlocal pausen
        pausen += 1
        ziel, frist = durchlaeufe + 2, time.monotonic() + 30
        while durchlaeufe < ziel and time.monotonic() < frist:
            time.sleep(0.01)

    def pruefstand() -> None:
        for nr in (1, 2, 3):
            schreibe_lastzyklus(
                P1, nr, ordner, zufall(1, P1, nr), pause=bis_der_dienst_hingesehen_hat
            )

    schreiber = threading.Thread(target=pruefstand, daemon=True)
    schreiber.start()
    while schreiber.is_alive():
        bericht = dienst.durchlauf()
        assert bericht.fehler == {}
        durchlaeufe += 1
    dienst.durchlauf()

    assert pausen >= 3  # jede Datei lag mindestens einmal halbfertig da
    assert durchlaeufe >= 2 * pausen  # und der Dienst hat sie so gesehen
    lokal = sorted(ordner.glob("*.tdms"))
    assert len(lokal) == 3
    im_speicher = fassungen(s3, bucket)
    # Genau eine Fassung je Datei: Es ging nie eine unfertige Datei hoch
    assert im_speicher == {f"rohdaten/P1/{datetime.now(UTC):%Y/%m/%d}/{p.name}": 1 for p in lokal}
    for pfad in lokal:
        schluessel = f"rohdaten/P1/{datetime.now(UTC):%Y/%m/%d}/{pfad.name}"
        objekt = s3.get_object(Bucket=bucket, Key=schluessel)
        assert hashlib.sha256(objekt["Body"].read()).hexdigest() == sha256(pfad)
        assert objekt["Metadata"]["sha256"] == sha256(pfad)


def test_nachlieferung_wird_fassung_und_doppelte_lieferung_nicht(
    dienst: Uebergabe, s3: S3Client, bucket: str
) -> None:
    ordner = dienst.e.ordner
    schreibe_lastzyklus(P1, 1, ordner, zufall(1, P1, 1))
    assert dienst.durchlauf().hochgeladen == ["P1-V001_0001.tdms"]

    schreibe_lastzyklus(P1, 1, ordner, zufall(1, P1, 1))  # gleicher Inhalt
    assert dienst.durchlauf().uebergangen == ["P1-V001_0001.tdms"]
    assert list(fassungen(s3, bucket).values()) == [1]

    schreibe_lastzyklus(P1, 1, ordner, zufall(1, P1, 1, variante=1))  # anderer Inhalt
    assert dienst.durchlauf().hochgeladen == ["P1-V001_0001.tdms"]
    assert list(fassungen(s3, bucket).values()) == [2]


def test_geloescht_wird_erst_nach_quittung_und_frist(
    dienst: Uebergabe, s3: S3Client, bucket: str
) -> None:
    pfad = schreibe_lastzyklus(P1, 1, dienst.e.ordner, zufall(1, P1, 1))
    dienst.durchlauf()
    (schluessel,) = fassungen(s3, bucket)
    in_drei_wochen = datetime.now(UTC) + timedelta(days=21)

    assert dienst.durchlauf(in_drei_wochen).geloescht == []  # keine Quittung, kein Löschen

    quittung = json.dumps({"schluessel": schluessel, "sha256": sha256(pfad)}).encode()
    s3.put_object(Bucket=bucket, Key=schluessel_quittung(schluessel, sha256(pfad)), Body=quittung)

    assert dienst.durchlauf().bestaetigt == ["P1-V001_0001.tdms"]
    assert pfad.exists()  # die Frist läuft noch
    assert dienst.durchlauf(in_drei_wochen).geloescht == ["P1-V001_0001.tdms"]
    assert not pfad.exists()
    assert fassungen(s3, bucket) == {schluessel: 1}  # im Speicher bleibt die Datei


def test_abgebrochener_lauf_wird_gemeldet(dienst: Uebergabe, s3: S3Client, bucket: str) -> None:
    abgebrochen = schreibe_lastzyklus(P1, 4, dienst.e.ordner, zufall(1, P1, 4), abbruch_nach=2)
    vorgestern = time.time() - 2 * 86400
    os.utime(abgebrochen, (vorgestern, vorgestern))

    bericht = dienst.durchlauf()

    assert bericht.gemeldet == ["P1-V001_0004.tdms.tmp"]
    meldung = json.loads(
        s3.get_object(Bucket=bucket, Key="meldungen/P1/P1-V001_0004.tdms.tmp.json")["Body"].read()
    )
    assert meldung["art"] == "liegen_geblieben"
    assert fassungen(s3, bucket) == {}
    assert abgebrochen.exists()


def test_unterwegs_veraenderte_datei_lehnt_der_speicher_ab(
    dienst: Uebergabe, s3: S3Client, bucket: str
) -> None:
    pfad = schreibe_lastzyklus(P1, 1, dienst.e.ordner, zufall(1, P1, 1))

    with pytest.raises(ClientError):
        dienst.speicher.lege_ab("rohdaten/P1/x.tdms", pfad, hashlib.sha256(b"anderes").hexdigest())

    assert fassungen(s3, bucket) == {}
    assert dienst.speicher.lies("rohdaten/P1/x.tdms") is None


def test_der_speicher_meldet_messdateien_und_lebenszeichen(
    dienst: Uebergabe, s3: S3Client, bucket: str
) -> None:
    """Die Messdatei wird verbucht, das Lebenszeichen nur an die Oberfläche weitergesagt."""
    schreibe_lastzyklus(P1, 1, dienst.e.ordner, zufall(1, P1, 1))
    dienst.durchlauf()
    (schluessel,) = fassungen(s3, bucket)
    assert dienst.speicher.lies("lebenszeichen/P1.json") is not None
    erwartet = {schluessel, "lebenszeichen/P1.json"}

    frist = time.monotonic() + 20
    while not erwartet <= gemeldete_schluessel(bucket) and time.monotonic() < frist:
        time.sleep(0.5)

    assert gemeldete_schluessel(bucket) == erwartet
