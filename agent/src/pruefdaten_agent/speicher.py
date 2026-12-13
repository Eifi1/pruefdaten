"""Was der Übergabedienst vom Objektspeicher braucht, und die Umsetzung für S3."""

import base64
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

# Bis zu dieser Grösse geht eine Datei in einem Stück hoch. Nur dann prüft der Speicher
# die SHA-256 der ganzen Datei.
GROESSTE_DATEI_BYTE = 4 * 1024**3


class Speicher(Protocol):
    def lege_ab(
        self, schluessel: str, pfad: Path, sha256: str, merkmale: dict[str, str] | None = None
    ) -> str:
        """Lädt die Datei hoch und gibt die Kennung der Fassung zurück.

        Der Speicher muss ablehnen, wenn der Inhalt nicht zur Prüfsumme passt. Die Merkmale
        hängen am Objekt und sagen der Plattform etwa, dass der Lauf abgebrochen ist.
        """
        ...

    def schreibe(self, schluessel: str, inhalt: bytes) -> None: ...

    def lies(self, schluessel: str) -> bytes | None:
        """Der Inhalt des Objekts oder None, wenn es das Objekt nicht gibt."""
        ...


class S3Speicher:
    def __init__(self, endpunkt: str, bucket: str, zugang: str, geheimnis: str) -> None:
        self.bucket = bucket
        self.s3: S3Client = boto3.client(
            "s3",
            endpoint_url=endpunkt,
            aws_access_key_id=zugang,
            aws_secret_access_key=geheimnis,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
        )

    def lege_ab(
        self, schluessel: str, pfad: Path, sha256: str, merkmale: dict[str, str] | None = None
    ) -> str:
        if pfad.stat().st_size > GROESSTE_DATEI_BYTE:
            raise ValueError(f"{pfad.name} ist grösser als 4 GB und geht nicht in einem Stück hoch")
        with pfad.open("rb") as inhalt:
            antwort = self.s3.put_object(
                Bucket=self.bucket,
                Key=schluessel,
                Body=inhalt,
                ChecksumSHA256=base64.b64encode(bytes.fromhex(sha256)).decode(),
                Metadata={"sha256": sha256, **(merkmale or {})},
            )
        return antwort.get("VersionId", "")

    def schreibe(self, schluessel: str, inhalt: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=schluessel, Body=inhalt)

    def lies(self, schluessel: str) -> bytes | None:
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=schluessel)["Body"].read()
        except ClientError as fehler:
            if fehler.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
                return None
            raise
