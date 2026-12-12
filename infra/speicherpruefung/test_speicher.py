"""Was der Objektspeicher können muss, damit der Weg einer Messdatei hält.

Jeder Test steht für eine Anforderung. Die Prüfung kennt kein bestimmtes Produkt.
"""

import base64
import hashlib
import json
import os
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

SCHLUESSEL = "rohdaten/P1/2026/03/04/lauf_002.tdms"
EMPFAENGER = os.environ.get("EREIGNIS_EMPFAENGER", "http://localhost:9010")
EREIGNIS_ZIEL = os.environ.get("EREIGNIS_ZIEL", "arn:rustfs:sqs:us-east-1:primary:webhook")


def sha256(inhalt: bytes) -> str:
    return base64.b64encode(hashlib.sha256(inhalt).digest()).decode()


def vorhanden(s3: S3Client, bucket: str, schluessel: str) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=schluessel)
    except ClientError as fehler:
        if fehler.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
            return False
        raise
    return True


def test_nachlieferung_ergibt_eine_neue_fassung(
    s3: S3Client, neuer_bucket: Callable[..., str]
) -> None:
    bucket = neuer_bucket()
    erste = s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"erste Lieferung")["VersionId"]
    zweite = s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"Nachlieferung")["VersionId"]

    assert erste != zweite
    assert s3.get_object(Bucket=bucket, Key=SCHLUESSEL)["Body"].read() == b"Nachlieferung"
    alt = s3.get_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=erste)
    assert alt["Body"].read() == b"erste Lieferung"


def test_loeschen_setzt_nur_einen_vermerk(s3: S3Client, neuer_bucket: Callable[..., str]) -> None:
    bucket = neuer_bucket()
    fassung = s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"Messdaten")["VersionId"]

    s3.delete_object(Bucket=bucket, Key=SCHLUESSEL)

    assert not vorhanden(s3, bucket, SCHLUESSEL)
    gerettet = s3.get_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=fassung)
    assert gerettet["Body"].read() == b"Messdaten"


def test_pruefsumme_wird_gespeichert(s3: S3Client, neuer_bucket: Callable[..., str]) -> None:
    bucket = neuer_bucket()
    inhalt = b"Messdaten mit bekannter Pruefsumme"
    s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=inhalt, ChecksumSHA256=sha256(inhalt))

    kopf = s3.head_object(Bucket=bucket, Key=SCHLUESSEL, ChecksumMode="ENABLED")

    assert kopf["ChecksumSHA256"] == sha256(inhalt)


def test_falsche_pruefsumme_wird_abgelehnt(s3: S3Client, neuer_bucket: Callable[..., str]) -> None:
    bucket = neuer_bucket()

    with pytest.raises(ClientError):
        s3.put_object(
            Bucket=bucket,
            Key=SCHLUESSEL,
            Body=b"unterwegs veraendert",
            ChecksumSHA256=sha256(b"was der Messrechner abgeschickt hat"),
        )

    assert not vorhanden(s3, bucket, SCHLUESSEL)


def test_unvollstaendiges_hochladen_ist_nicht_sichtbar(
    s3: S3Client, neuer_bucket: Callable[..., str]
) -> None:
    bucket = neuer_bucket()
    hochladen = s3.create_multipart_upload(Bucket=bucket, Key=SCHLUESSEL)["UploadId"]
    teil = s3.upload_part(
        Bucket=bucket, Key=SCHLUESSEL, UploadId=hochladen, PartNumber=1, Body=b"erster Teil"
    )

    assert not vorhanden(s3, bucket, SCHLUESSEL)
    assert s3.list_objects_v2(Bucket=bucket)["KeyCount"] == 0

    s3.complete_multipart_upload(
        Bucket=bucket,
        Key=SCHLUESSEL,
        UploadId=hochladen,
        MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": teil["ETag"]}]},
    )
    assert vorhanden(s3, bucket, SCHLUESSEL)


def test_loeschschutz_haelt_eine_fassung(s3: S3Client, neuer_bucket: Callable[..., str]) -> None:
    bucket = neuer_bucket(loeschschutz=True)
    fassung = s3.put_object(
        Bucket=bucket,
        Key=SCHLUESSEL,
        Body=b"Rohdaten",
        ObjectLockMode="GOVERNANCE",
        ObjectLockRetainUntilDate=datetime.now(UTC) + timedelta(hours=1),
    )["VersionId"]

    with pytest.raises(ClientError):
        s3.delete_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=fassung)

    geschuetzt = s3.get_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=fassung)
    assert geschuetzt["Body"].read() == b"Rohdaten"


def _gemeldete_schluessel() -> set[str]:
    with urllib.request.urlopen(f"{EMPFAENGER}/ereignisse", timeout=5) as antwort:
        meldungen: list[dict[str, Any]] = json.load(antwort)
    return {
        eintrag["s3"]["object"]["key"]
        for meldung in meldungen
        for eintrag in meldung.get("Records", [])
    }


def test_neues_objekt_wird_gemeldet(s3: S3Client, neuer_bucket: Callable[..., str]) -> None:
    bucket = neuer_bucket()
    s3.put_bucket_notification_configuration(
        Bucket=bucket,
        NotificationConfiguration={
            "QueueConfigurations": [{"QueueArn": EREIGNIS_ZIEL, "Events": ["s3:ObjectCreated:*"]}]
        },
    )
    schluessel = f"rohdaten/P1/{bucket}.tdms"
    s3.put_object(Bucket=bucket, Key=schluessel, Body=b"neue Messdatei")

    frist = time.monotonic() + 20
    while time.monotonic() < frist:
        # Der Schlüssel kommt in der Meldung kodiert an, deshalb ohne Sonderzeichen vergleichen
        if any(bucket in gemeldet for gemeldet in _gemeldete_schluessel()):
            return
        time.sleep(0.5)
    pytest.fail("Der Speicher hat das neue Objekt nicht innert 20 Sekunden gemeldet")
