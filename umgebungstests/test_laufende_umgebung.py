"""Die laufende Entwicklung oder Umgebung, ohne dass der Test etwas anstösst.

Der Speicher meldet an den Eingang, der verbucht, und die Steuerung verarbeitet.
"""

import hashlib
import json
import time
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import TYPE_CHECKING

import pytest
from infra.einrichten import BUCKET
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import (
    Bericht,
    Datei,
    Ereignis,
    Fassung,
    Pruefstand,
    Untersuchung,
)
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
        sitzung.execute(delete(Untersuchung).where(Untersuchung.datei_id.in_(eigene)))
        sitzung.execute(delete(Fassung).where(Fassung.datei_id.in_(eigene)))
        sitzung.execute(delete(Datei).where(Datei.schluessel.startswith(f"rohdaten/{name}/")))
        sitzung.execute(delete(Pruefstand).where(Pruefstand.name == name))
        sitzung.execute(delete(Bericht).where(Bericht.pruefstand == name))
    datenbank.dispose()
    for vorsatz in (f"rohdaten/{name}/", f"quittung/rohdaten/{name}/", f"berichte/{name}/"):
        for seite in s3.get_paginator("list_object_versions").paginate(
            Bucket=BUCKET, Prefix=vorsatz
        ):
            for eintrag in [*seite.get("Versions", []), *seite.get("DeleteMarkers", [])]:
                s3.delete_object(Bucket=BUCKET, Key=eintrag["Key"], VersionId=eintrag["VersionId"])


def test_eine_abgelegte_datei_wird_von_selbst_verbucht_und_verarbeitet(
    s3: S3Client, pruefstand: str
) -> None:
    schluessel = f"rohdaten/{pruefstand}/2026/03/04/lauf.tdms"

    s3.put_object(Bucket=BUCKET, Key=schluessel, Body=b"keine Messdatei")

    datenbank = motor()
    frist = time.monotonic() + 30
    gebucht = None
    while gebucht is None and time.monotonic() < frist:
        with Session(datenbank) as sitzung:
            gebucht = sitzung.scalars(
                select(Ereignis)
                .join(Datei, Datei.id == Ereignis.datei_id)
                .where(Datei.schluessel == schluessel)
                .order_by(Ereignis.id)
                .limit(1)
            ).one_or_none()
        time.sleep(0.2)
    assert gebucht is not None, "Der Eingang hat die Datei nicht verbucht"
    assert (gebucht.status_neu, gebucht.wer) == ("eingegangen", "eingang")
    # Die Quittung kommt erst nach dem Verbuchen
    while not (
        anzahl := s3.list_objects_v2(Bucket=BUCKET, Prefix=f"quittung/{schluessel}/")["KeyCount"]
    ):
        assert time.monotonic() < frist, "Der Eingang hat nicht quittiert"
        time.sleep(0.2)
    assert anzahl == 1

    # Die Steuerung findet die Datei und lässt sie verarbeiten. Der Inhalt ist keine
    # Messdatei, also endet sie in der Quarantäne. So bleibt nach dem Test nichts in den
    # Kennwerten zurück.
    frist = time.monotonic() + 120
    status = "eingegangen"
    while status == "eingegangen" and time.monotonic() < frist:
        with Session(datenbank) as sitzung:
            status, grund = sitzung.execute(
                select(Datei.status, Datei.quarantaene_grund).where(Datei.schluessel == schluessel)
            ).one()
        time.sleep(0.5)
    datenbank.dispose()
    assert status == "quarantaene", "Die Steuerung hat die Datei nicht verarbeitet"
    assert grund is not None
    assert grund.startswith("Die Datei lässt sich nicht als TDMS lesen")


def test_ein_bericht_des_messrechners_wird_von_selbst_verbucht(
    s3: S3Client, pruefstand: str
) -> None:
    schluessel = f"rohdaten/{pruefstand}/2026/03/04/lauf.tdms"
    s3.put_object(Bucket=BUCKET, Key=schluessel, Body=b"keine Messdatei")
    datenbank = motor()

    def fassung() -> Fassung | None:
        with Session(datenbank) as sitzung:
            return sitzung.scalars(
                select(Fassung)
                .join(Datei, Datei.id == Fassung.datei_id)
                .where(Datei.schluessel == schluessel)
            ).one_or_none()

    frist = time.monotonic() + 30
    while fassung() is None and time.monotonic() < frist:
        time.sleep(0.2)
    assert fassung() is not None, "Der Eingang hat die Datei nicht verbucht"

    abgeholt = "2026-03-04T09:00:00+00:00"
    bericht = {
        "pruefstand": pruefstand,
        "zeit": abgeholt,
        "ereignisse": [
            {
                "art": "abgeholt",
                "schluessel": schluessel,
                "sha256": hashlib.sha256(b"keine Messdatei").hexdigest(),
                "am": abgeholt,
            }
        ],
    }
    s3.put_object(
        Bucket=BUCKET,
        Key=f"berichte/{pruefstand}/2026/03/04/090000000000.json",
        Body=json.dumps(bericht).encode(),
    )

    frist = time.monotonic() + 30
    while (gefunden := fassung()) and gefunden.abgeholt_am is None and time.monotonic() < frist:
        time.sleep(0.2)
    datenbank.dispose()
    assert gefunden is not None
    assert gefunden.abgeholt_am is not None, "Der Eingang hat den Bericht nicht verbucht"
    assert gefunden.abgeholt_am == datetime.fromisoformat(abgeholt)
