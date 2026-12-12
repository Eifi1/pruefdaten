"""Zugang zum Objektspeicher für die Speicherprüfung.

Die Prüfung läuft gegen jeden Speicher mit S3-Schnittstelle. Ohne SPEICHER_ENDPUNKT wird sie
übersprungen. In der Pipeline gilt ein Überspringen als Fehler.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.config import Config

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

ENDPUNKT = os.environ.get("SPEICHER_ENDPUNKT")


@pytest.fixture(scope="session")
def s3() -> S3Client:
    if not ENDPUNKT:
        pytest.skip("SPEICHER_ENDPUNKT ist nicht gesetzt")
    return boto3.client(
        "s3",
        endpoint_url=ENDPUNKT,
        aws_access_key_id=os.environ["SPEICHER_ZUGANG"],
        aws_secret_access_key=os.environ["SPEICHER_GEHEIMNIS"],
        region_name=os.environ.get("SPEICHER_REGION", "us-east-1"),
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 2}),
    )


def _leeren(s3: S3Client, bucket: str) -> None:
    """Alle Fassungen und Löschvermerke entfernen, auch geschützte."""
    for seite in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for eintrag in [*seite.get("Versions", []), *seite.get("DeleteMarkers", [])]:
            s3.delete_object(
                Bucket=bucket,
                Key=eintrag["Key"],
                VersionId=eintrag["VersionId"],
                BypassGovernanceRetention=True,
            )
    for hochladen in s3.list_multipart_uploads(Bucket=bucket).get("Uploads", []):
        s3.abort_multipart_upload(
            Bucket=bucket, Key=hochladen["Key"], UploadId=hochladen["UploadId"]
        )


@pytest.fixture
def neuer_bucket(s3: S3Client) -> Iterator[Callable[..., str]]:
    """Legt Buckets mit Fassungen an und räumt sie nach dem Test wieder ab."""
    angelegt: list[str] = []

    def anlegen(*, loeschschutz: bool = False) -> str:
        name = f"pruefung-{uuid.uuid4().hex[:12]}"
        s3.create_bucket(Bucket=name, ObjectLockEnabledForBucket=loeschschutz)
        angelegt.append(name)
        s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
        return name

    yield anlegen
    for name in angelegt:
        _leeren(s3, name)
        s3.delete_bucket(Bucket=name)
