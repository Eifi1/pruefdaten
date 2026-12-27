"""Alte Fassungen der Lebenszeichen: Der Abgleich räumt sie auf, sonst nichts."""

from datetime import UTC, datetime, timedelta

import pytest
from mypy_boto3_s3 import S3Client
from sqlalchemy import select

from pruefdaten_datenbank.modelle import Abgleichslauf
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verbuchen import abgleich
from pruefdaten_plattform.zugriff import Zugriff

LEBENSZEICHEN = "lebenszeichen/P1.json"


def fassungen(s3: S3Client, bucket: str, vorsatz: str) -> int:
    seiten = s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=vorsatz)
    return sum(len(seite.get("Versions", [])) for seite in seiten)


def test_nur_alte_fassungen_der_lebenszeichen_verschwinden(
    speicher: S3Speicher, s3: S3Client, bucket: str
) -> None:
    for n in range(3):
        speicher.schreibe(LEBENSZEICHEN, b'{"n": %d}' % n)
    speicher.schreibe("rohdaten/P1/2026/03/04/a.tdms", b"eins")
    speicher.schreibe("rohdaten/P1/2026/03/04/a.tdms", b"zwei")
    jetzt = datetime.now(UTC)

    # Alle jünger als die Grenze: alles bleibt
    assert speicher.loesche_alte_fassungen("lebenszeichen/", jetzt - timedelta(hours=1)) == 0
    assert speicher.loesche_alte_fassungen("lebenszeichen/", jetzt + timedelta(minutes=1)) == 2

    assert fassungen(s3, bucket, "lebenszeichen/") == 1
    assert speicher.lies(LEBENSZEICHEN) == b'{"n": 2}'  # die jüngste bleibt
    with pytest.raises(ValueError, match="bleiben alle Fassungen"):
        speicher.loesche_alte_fassungen("rohdaten/", jetzt + timedelta(days=1))
    assert fassungen(s3, bucket, "rohdaten/") == 2


def test_viele_alte_fassungen_gehen_in_mehreren_anfragen(
    speicher: S3Speicher, s3: S3Client, bucket: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pruefdaten_plattform.speicher.JE_LOESCHUNG", 2)
    for n in range(6):
        speicher.schreibe(LEBENSZEICHEN, b'{"n": %d}' % n)

    spaeter = datetime.now(UTC) + timedelta(minutes=1)
    assert speicher.loesche_alte_fassungen("lebenszeichen/", spaeter) == 5

    assert fassungen(s3, bucket, "lebenszeichen/") == 1
    assert speicher.lies(LEBENSZEICHEN) == b'{"n": 5}'


def test_der_abgleich_raeumt_auf_und_haelt_es_fest(zugriff: Zugriff) -> None:
    for n in range(4):
        zugriff.speicher.schreibe(LEBENSZEICHEN, b'{"n": %d}' % n)

    # Eine Stunde bleiben sie zum Nachsehen, länger nicht
    jetzt = datetime.now(UTC)
    assert abgleich(zugriff, jetzt=jetzt + timedelta(minutes=55)).alte_lebenszeichen == 0
    lauf = abgleich(zugriff, jetzt=jetzt + timedelta(minutes=65))

    assert lauf.alte_lebenszeichen == 3
    with zugriff.sitzungen() as sitzung:
        festgehalten = sitzung.scalars(
            select(Abgleichslauf).order_by(Abgleichslauf.id.desc()).limit(1)
        ).one()
    assert festgehalten.alte_lebenszeichen == 3
    assert "alte_lebenszeichen" not in festgehalten.schluessel  # dort stehen nur Schlüssel
