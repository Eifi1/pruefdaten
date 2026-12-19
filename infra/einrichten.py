"""Richtet den Bucket im Objektspeicher ein. Mehrfach ausführbar.

  uv run python infra/einrichten.py

Der Bucket führt Fassungen und kann einzelne Fassungen vor dem Löschen schützen. Gemeldet
werden neue Objekte unter rohdaten/, berichte/, lebenszeichen/ und meldungen/. Quittungen,
Vorschauen und Entscheide schreibt die Plattform selbst, sie lösen keine Meldung aus. Alte
Fassungen der Lebenszeichen löscht der Speicher nach einem Tag.

Der Bucket pruefdaten meldet an den Eingang der Plattform. Die Buckets der Tests melden an
den Empfänger der Tests.
"""

import os
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

# Wofür der Speicher den Eingang benachrichtigt. Gleich wie VORSAETZE im Eingang der
# Plattform, ein Test vergleicht beide.
VORSAETZE = ("rohdaten", "berichte", "lebenszeichen", "meldungen")
# Das Lebenszeichen überschreibt jeder Durchlauf eines Übergabedienstes. Der Bucket behält
# jede alte Fassung, und RustFS wird mit jeder langsamer (gemessen: Schreiben 17 ms bei 100
# Fassungen, 80 ms bei 10'000). Alte Fassungen darunter fallen darum nach einem Tag weg.
AUFRAEUMEN: BucketLifecycleConfigurationTypeDef = {
    "Rules": [
        {
            "ID": "alte-lebenszeichen",
            "Status": "Enabled",
            "Filter": {"Prefix": "lebenszeichen/"},
            "NoncurrentVersionExpiration": {"NoncurrentDays": 1},
        }
    ]
}

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_s3.type_defs import BucketLifecycleConfigurationTypeDef

BUCKET = "pruefdaten"
# Die Ziele sind beim Speicher eingetragen: in infra/compose.yaml und infra/entwicklung.py
ZIEL_PLATTFORM = os.environ.get("EREIGNIS_ZIEL", "arn:rustfs:sqs:us-east-1:plattform:webhook")
ZIEL_TESTS = "arn:rustfs:sqs:us-east-1:primary:webhook"


def verbinde() -> S3Client:
    """Zugang aus der Umgebung, sonst gilt der lokale Speicher auf Port 9000."""
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("SPEICHER_ENDPUNKT", "http://localhost:9000"),
        aws_access_key_id=os.environ.get("SPEICHER_ZUGANG", "pruefdaten"),
        aws_secret_access_key=os.environ.get("SPEICHER_GEHEIMNIS", "nur-lokal-nur-lokal"),
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 2}),
    )


def richte_ein(s3: S3Client, bucket: str, ziel: str = ZIEL_TESTS) -> None:
    try:
        s3.create_bucket(Bucket=bucket, ObjectLockEnabledForBucket=True)
    except ClientError as fehler:
        if fehler.response["Error"]["Code"] not in {
            "BucketAlreadyOwnedByYou",
            "BucketAlreadyExists",
        }:
            raise
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration=AUFRAEUMEN)
    s3.put_bucket_notification_configuration(
        Bucket=bucket,
        NotificationConfiguration={
            # Messdateien und Berichte werden verbucht, Lebenszeichen und Meldungen liegen
            # gebliebener Messungen nur an die Oberfläche weitergereicht
            "QueueConfigurations": [
                {
                    "QueueArn": ziel,
                    "Events": ["s3:ObjectCreated:*"],
                    "Filter": {
                        "Key": {"FilterRules": [{"Name": "prefix", "Value": f"{vorsatz}/"}]}
                    },
                }
                for vorsatz in VORSAETZE
            ]
        },
    )


def raeume_ab(s3: S3Client, bucket: str) -> None:
    """Entfernt einen Bucket mit allen Fassungen. Nur für Tests."""
    for seite in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for eintrag in [*seite.get("Versions", []), *seite.get("DeleteMarkers", [])]:
            s3.delete_object(
                Bucket=bucket,
                Key=eintrag["Key"],
                VersionId=eintrag["VersionId"],
                BypassGovernanceRetention=True,
            )
    s3.delete_bucket(Bucket=bucket)


if __name__ == "__main__":
    richte_ein(verbinde(), BUCKET, ZIEL_PLATTFORM)
    print(f"Bucket {BUCKET} ist eingerichtet und meldet an die Plattform")
