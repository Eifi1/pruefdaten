"""Tests, die den laufenden Speicher und die Datenbank brauchen: make entwicklung.

Jeder Test bekommt einen eigenen Bucket und, wenn er die Plattform prüft, eine eigene
Datenbank. Die Buckets der Tests melden an den Empfänger der Tests und nicht an den
Eingang der laufenden Umgebung.
"""

import functools
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from infra.einrichten import richte_ein, verbinde
from sqlalchemy import create_engine
from testhilfen.datenbank import neue_datenbank
from testhilfen.speicher import raeume_ab
from umgebungstests.hilfen import Hochladen, Messrechner, lade_hoch
from umgebungstests.welt import Welt, baue_welt

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.speicher import S3Speicher as SpeicherDesMessrechners
from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_datenbank.verbindung import Sitzungen, sitzungen_zu
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.zugriff import Zugriff

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

ENDPUNKT = os.environ.get("SPEICHER_ENDPUNKT", "http://localhost:9000")
ZUGANG = os.environ.get("SPEICHER_ZUGANG", "pruefdaten")
GEHEIMNIS = os.environ.get("SPEICHER_GEHEIMNIS", "nur-lokal-nur-lokal")


@pytest.fixture(scope="session")
def s3() -> S3Client:
    return verbinde()


@contextmanager
def eigener_bucket(s3: S3Client) -> Iterator[str]:
    name = f"uebergabe-{uuid.uuid4().hex[:12]}"
    richte_ein(s3, name)
    try:
        yield name
    finally:
        raeume_ab(s3, name)


@contextmanager
def eigene_sitzungen(vorlage: str) -> Iterator[Sitzungen]:
    with neue_datenbank(vorlage) as ziel:
        motor = create_engine(ziel)
        try:
            yield sitzungen_zu(motor)
        finally:
            motor.dispose()


def plattformspeicher(bucket: str) -> S3Speicher:
    """Der Speicher, wie die Plattform ihn sieht."""
    return S3Speicher(ENDPUNKT, bucket, ZUGANG, GEHEIMNIS)


@pytest.fixture
def bucket(s3: S3Client) -> Iterator[str]:
    with eigener_bucket(s3) as name:
        yield name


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


@pytest.fixture(scope="session")
def vorlage() -> Iterator[str]:
    """Eine leere Datenbank auf dem neuesten Stand des Schemas. Jeder Test kopiert sie."""
    with neue_datenbank() as ziel:
        auf_stand(ziel)
        yield ziel


@pytest.fixture
def sitzungen(vorlage: str) -> Iterator[Sitzungen]:
    """Eine eigene Datenbank."""
    with eigene_sitzungen(vorlage) as eigene:
        yield eigene


@pytest.fixture
def speicher(bucket: str) -> S3Speicher:
    return plattformspeicher(bucket)


@pytest.fixture
def zugriff(sitzungen: Sitzungen, speicher: S3Speicher) -> Zugriff:
    """Buchführung und Speicher, wie die Plattform sie braucht."""
    return Zugriff(sitzungen, speicher)


@pytest.fixture(name="lade_hoch")
def _lade_hoch(speicher: S3Speicher) -> Hochladen:
    """Legt eine Datei mit Prüfsumme ab, wie der Übergabedienst es tut. Gibt die SHA-256 zurück."""
    return functools.partial(lade_hoch, speicher)


@pytest.fixture
def welt(zugriff: Zugriff, speicher: S3Speicher, tmp_path: Path) -> Welt:
    """Ein kleiner Dauerlauf mit Störfällen, für diesen Test allein."""
    return baue_welt(zugriff, speicher, tmp_path)
