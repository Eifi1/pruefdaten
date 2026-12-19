"""Tests, die den laufenden Speicher und die Datenbank brauchen: make entwicklung.

Jeder Test bekommt einen eigenen Bucket und, wenn er die Plattform prüft, eine eigene
Datenbank. Die Buckets der Tests melden an den Empfänger der Tests und nicht an den
Eingang der laufenden Umgebung.
"""

import base64
import hashlib
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from infra.einrichten import raeume_ab, richte_ein, verbinde
from infra.testdatenbank import neue_datenbank
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from umgebungstests.hilfen import Hochladen, Messrechner

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.speicher import S3Speicher as SpeicherDesMessrechners
from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_plattform.speicher import S3Speicher

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

ENDPUNKT = os.environ.get("SPEICHER_ENDPUNKT", "http://localhost:9000")
ZUGANG = os.environ.get("SPEICHER_ZUGANG", "pruefdaten")
GEHEIMNIS = os.environ.get("SPEICHER_GEHEIMNIS", "nur-lokal-nur-lokal")


@pytest.fixture(scope="session")
def s3() -> S3Client:
    return verbinde()


@pytest.fixture
def bucket(s3: S3Client) -> Iterator[str]:
    name = f"uebergabe-{uuid.uuid4().hex[:12]}"
    richte_ein(s3, name)
    yield name
    raeume_ab(s3, name)


@pytest.fixture
def messrechner(bucket: str, tmp_path: Path) -> Iterator[Messrechner]:
    """Der Übergabedienst eines Prüfstands mit eigenem Ordner und eigenem Journal."""
    dienste: dict[str, Uebergabe] = {}

    def dienst(pruefstand: str) -> Uebergabe:
        if pruefstand not in dienste:
            ordner = tmp_path / pruefstand
            ordner.mkdir()
            einstellung = Einstellung(
                pruefstand=pruefstand,
                ordner=ordner,
                journal=tmp_path / f"journal-{pruefstand}.sqlite",
                endpunkt=ENDPUNKT,
                bucket=bucket,
            )
            dienste[pruefstand] = Uebergabe(
                einstellung,
                SpeicherDesMessrechners(ENDPUNKT, bucket, ZUGANG, GEHEIMNIS),
                Journal(einstellung.journal),
            )
        return dienste[pruefstand]

    yield dienst
    for einer in dienste.values():
        einer.journal.schliesse()


@pytest.fixture
def dienst(messrechner: Messrechner) -> Uebergabe:
    """Der Übergabedienst von Prüfstand P1."""
    return messrechner("P1")


@pytest.fixture
def sitzungen() -> Iterator[sessionmaker[Session]]:
    """Eine eigene Datenbank auf dem neuesten Stand des Schemas."""
    with neue_datenbank() as ziel:
        auf_stand(ziel)
        motor = create_engine(ziel)
        yield sessionmaker(motor, expire_on_commit=False)
        motor.dispose()


@pytest.fixture
def speicher(bucket: str) -> S3Speicher:
    """Der Speicher, wie die Plattform ihn sieht."""
    return S3Speicher(ENDPUNKT, bucket, ZUGANG, GEHEIMNIS)


@pytest.fixture
def lade_hoch(s3: S3Client, bucket: str) -> Hochladen:
    """Legt eine Datei mit Prüfsumme ab, wie der Übergabedienst es tut. Gibt die SHA-256 zurück."""

    def hochladen(pfad: Path, schluessel: str) -> str:
        summe = hashlib.sha256(pfad.read_bytes())
        s3.put_object(
            Bucket=bucket,
            Key=schluessel,
            Body=pfad.read_bytes(),
            ChecksumSHA256=base64.b64encode(summe.digest()).decode(),
        )
        return summe.hexdigest()

    return hochladen
