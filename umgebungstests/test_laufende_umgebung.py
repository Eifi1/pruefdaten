"""Die laufende Umgebung aus make umgebung: Der Speicher meldet an den Eingang im Container."""

import time
import uuid
from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
from infra.einrichten import BUCKET
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import Datei, Ereignis, Fassung, Pruefstand
from pruefdaten_datenbank.verbindung import motor

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


@pytest.fixture
def pruefstand(s3: S3Client) -> Iterator[str]:
    """Ein Prüfstand nur für diesen Test. Danach ist von ihm nichts mehr da."""
    name = f"T-{uuid.uuid4().hex[:8]}"
    yield name
    datenbank = motor()
    with sessionmaker(datenbank).begin() as sitzung:
        eigene = select(Datei.id).where(Datei.schluessel.startswith(f"rohdaten/{name}/"))
        sitzung.execute(delete(Ereignis).where(Ereignis.datei_id.in_(eigene)))
        sitzung.execute(delete(Fassung).where(Fassung.datei_id.in_(eigene)))
        sitzung.execute(delete(Datei).where(Datei.schluessel.startswith(f"rohdaten/{name}/")))
        sitzung.execute(delete(Pruefstand).where(Pruefstand.name == name))
    datenbank.dispose()
    for vorsatz in (f"rohdaten/{name}/", f"quittung/rohdaten/{name}/"):
        for seite in s3.get_paginator("list_object_versions").paginate(
            Bucket=BUCKET, Prefix=vorsatz
        ):
            for eintrag in [*seite.get("Versions", []), *seite.get("DeleteMarkers", [])]:
                s3.delete_object(Bucket=BUCKET, Key=eintrag["Key"], VersionId=eintrag["VersionId"])


def test_speicher_meldet_an_den_eingang_und_der_verbucht(s3: S3Client, pruefstand: str) -> None:
    schluessel = f"rohdaten/{pruefstand}/2026/03/04/lauf.tdms"

    s3.put_object(Bucket=BUCKET, Key=schluessel, Body=b"Inhalt")

    datenbank = motor()
    frist = time.monotonic() + 30
    gebucht = None
    while gebucht is None and time.monotonic() < frist:
        with Session(datenbank) as sitzung:
            gebucht = sitzung.scalars(
                select(Ereignis)
                .join(Datei, Datei.id == Ereignis.datei_id)
                .where(Datei.schluessel == schluessel)
            ).one_or_none()
        time.sleep(0.2)
    datenbank.dispose()
    assert gebucht is not None, "Der Eingang hat die Datei nicht verbucht"
    assert (gebucht.status_neu, gebucht.wer) == ("eingegangen", "eingang")
    quittungen = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"quittung/{schluessel}/")
    assert quittungen["KeyCount"] == 1
