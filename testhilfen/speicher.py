"""Räumt die Buckets der Tests wieder weg."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def raeume_ab(s3: S3Client, bucket: str) -> None:
    """Entfernt einen Bucket mit allen Fassungen."""
    for seite in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        eintraege = [*seite.get("Versions", []), *seite.get("DeleteMarkers", [])]
        if eintraege:
            s3.delete_objects(
                Bucket=bucket,
                Delete={
                    "Objects": [{"Key": e["Key"], "VersionId": e["VersionId"]} for e in eintraege],
                    "Quiet": True,
                },
                BypassGovernanceRetention=True,
            )
    s3.delete_bucket(Bucket=bucket)
