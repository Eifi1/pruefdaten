"""Lesen aller kleinen Objekte unter einem Vorsatz: Nur Geändertes wird noch einmal geholt."""

import pytest
from mypy_boto3_s3 import S3Client

from pruefdaten_plattform.speicher import S3Speicher


def test_unveraendertes_wird_nicht_noch_einmal_geholt(
    speicher: S3Speicher, s3: S3Client, bucket: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    geholt: list[str] = []
    lies = speicher.lies

    def merke(schluessel: str) -> bytes | None:
        geholt.append(schluessel)
        return lies(schluessel)

    monkeypatch.setattr(speicher, "lies", merke)
    p1, p2 = "lebenszeichen/P1.json", "lebenszeichen/P2.json"
    speicher.schreibe(p1, b"eins")
    speicher.schreibe(p2, b"zwei")
    speicher.schreibe("meldungen/P1/a.json", b"anderes")

    assert speicher.inhalte("lebenszeichen/") == {p1: b"eins", p2: b"zwei"}
    assert speicher.inhalte("lebenszeichen/") == {p1: b"eins", p2: b"zwei"}
    assert sorted(geholt) == [p1, p2]

    speicher.schreibe(p1, b"neu")
    s3.delete_object(Bucket=bucket, Key=p2)

    assert speicher.inhalte("lebenszeichen/") == {p1: b"neu"}
    assert geholt[2:] == [p1]
    assert speicher.inhalte("gibt-es-nicht/") == {}
