"""Tests, die die lokale Umgebung brauchen: make umgebung."""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from infra.einrichten import raeume_ab, richte_ein, verbinde

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.speicher import S3Speicher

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
def dienst(bucket: str, tmp_path: Path) -> Iterator[Uebergabe]:
    """Der Übergabedienst von Prüfstand P1 mit eigenem Ordner und eigenem Bucket."""
    ordner = tmp_path / "P1"
    ordner.mkdir()
    einstellung = Einstellung(
        pruefstand="P1",
        ordner=ordner,
        journal=tmp_path / "journal.sqlite",
        endpunkt=ENDPUNKT,
        bucket=bucket,
    )
    journal = Journal(einstellung.journal)
    yield Uebergabe(einstellung, S3Speicher(ENDPUNKT, bucket, ZUGANG, GEHEIMNIS), journal)
    journal.schliesse()
