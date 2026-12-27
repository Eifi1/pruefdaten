"""Was die Plattform vom Objektspeicher braucht, und die Umsetzung für S3."""

import base64
import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from pruefdaten_plattform import LEBENSZEICHEN

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_s3.type_defs import ObjectIdentifierTypeDef


@dataclass(frozen=True)
class Objektfassung:
    kennung: str  # wie der Speicher die Fassung nennt
    groesse_byte: int
    geaendert: datetime


@dataclass(frozen=True)
class Bestand:
    """Was der Speicher zu einem Schlüssel hat."""

    fassungen: list[Objektfassung]  # die älteste zuerst
    geloescht: bool = False  # zuoberst liegt ein Löschvermerk des Speichers


class Speicher(Protocol):
    def bestand(self, vorsatz: str) -> dict[str, Bestand]:
        """Alle Schlüssel mit diesem Vorsatz und ihre Fassungen."""
        ...

    def pruefsumme(self, schluessel: str, kennung: str) -> str:
        """SHA-256 der Fassung als Hexadezimalzahl."""
        ...

    def merkmale(self, schluessel: str, kennung: str) -> dict[str, str]:
        """Was der Absender der Fassung mitgegeben hat, etwa «abgebrochen»."""
        ...

    def hole(self, schluessel: str, kennung: str, ziel: Path) -> None:
        """Lädt die Fassung in die Datei ziel."""
        ...

    def schluessel(self, vorsatz: str) -> set[str]:
        """Die Schlüssel der vorhandenen Objekte mit diesem Vorsatz."""
        ...

    def schreibe(self, schluessel: str, inhalt: bytes) -> None: ...

    def lies(self, schluessel: str) -> bytes | None:
        """Der Inhalt des Objekts oder None, wenn es das Objekt nicht gibt."""
        ...

    def inhalte(self, vorsatz: str) -> dict[str, bytes]:
        """Alle Objekte mit diesem Vorsatz samt Inhalt. Nur für wenige kleine."""
        ...

    def stuecke(self, schluessel: str, kennung: str) -> Iterator[bytes]:
        """Der Inhalt der Fassung in Stücken, zum Weiterreichen ohne Zwischenablage."""
        ...

    def loesche_alte_fassungen(self, vorsatz: str, vor: datetime) -> int:
        """Löscht alte Fassungen unter dem Vorsatz, nur wo das erlaubt ist (NUR_JUENGSTE)."""
        ...

    def entferne_loeschvermerk(self, schluessel: str) -> bool:
        """Nimmt den Löschvermerk zurück, der obenauf liegt. False, wenn keiner da war.

        Die Fassungen darunter sind dann wieder die gültigen.
        """
        ...


def _aelteste_zuerst(wie_gelistet: list[Objektfassung]) -> list[Objektfassung]:
    """Der Speicher listet die neueste Fassung zuerst.

    Umdrehen und dann stabil nach der Zeit sortieren: So stimmt die Reihenfolge auch bei
    gleichem Zeitstempel.
    """
    fassungen = wie_gelistet[::-1]
    fassungen.sort(key=lambda f: f.geaendert)
    return fassungen


# Wo nur die jüngste Fassung zählt: Jeder Durchlauf eines Übergabedienstes überschreibt sein
# Lebenszeichen, und RustFS wird mit jeder alten Fassung eines Objekts langsamer.
NUR_JUENGSTE = (f"{LEBENSZEICHEN}/",)
# So viele alte Fassungen löscht eine Anfrage. S3 erlaubt 1000, aber dafür brauchte RustFS bei
# einem Objekt mit 12'000 Fassungen rund 20 s: zu nah an der Wartegrenze von 60 s.
JE_LOESCHUNG = 250


class S3Speicher:
    def __init__(self, endpunkt: str, bucket: str, zugang: str, geheimnis: str) -> None:
        self.bucket = bucket
        # Vorsatz -> Schlüssel -> Kennung des Inhalts und der Inhalt, siehe inhalte
        self._gelesen: dict[str, dict[str, tuple[str, bytes]]] = {}
        self.s3: S3Client = boto3.client(
            "s3",
            endpoint_url=endpunkt,
            aws_access_key_id=zugang,
            aws_secret_access_key=geheimnis,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
        )

    def bestand(self, vorsatz: str) -> dict[str, Bestand]:
        fassungen: dict[str, list[Objektfassung]] = {}
        geloescht: set[str] = set()
        seiten = self.s3.get_paginator("list_object_versions").paginate(
            Bucket=self.bucket, Prefix=vorsatz
        )
        for seite in seiten:
            for eintrag in seite.get("Versions", []):
                fassungen.setdefault(eintrag["Key"], []).append(
                    Objektfassung(eintrag["VersionId"], eintrag["Size"], eintrag["LastModified"])
                )
            for vermerk in seite.get("DeleteMarkers", []):
                fassungen.setdefault(vermerk["Key"], [])
                if vermerk["IsLatest"]:
                    geloescht.add(vermerk["Key"])
        return {
            schluessel: Bestand(_aelteste_zuerst(liste), schluessel in geloescht)
            for schluessel, liste in fassungen.items()
        }

    def pruefsumme(self, schluessel: str, kennung: str) -> str:
        kopf = self.s3.head_object(
            Bucket=self.bucket, Key=schluessel, VersionId=kennung, ChecksumMode="ENABLED"
        )
        gespeichert = kopf.get("ChecksumSHA256", "")
        # In Stücken hochgeladene Objekte tragen eine zusammengesetzte Summe mit Bindestrich
        if gespeichert and "-" not in gespeichert:
            return base64.b64decode(gespeichert).hex()
        # Ohne Prüfsumme hochgeladen, etwa von Hand: selbst rechnen
        summe = hashlib.sha256()
        inhalt = self.s3.get_object(Bucket=self.bucket, Key=schluessel, VersionId=kennung)["Body"]
        for stueck in inhalt.iter_chunks(1024 * 1024):
            summe.update(stueck)
        return summe.hexdigest()

    def merkmale(self, schluessel: str, kennung: str) -> dict[str, str]:
        kopf = self.s3.head_object(Bucket=self.bucket, Key=schluessel, VersionId=kennung)
        return dict(kopf.get("Metadata", {}))

    def hole(self, schluessel: str, kennung: str, ziel: Path) -> None:
        self.s3.download_file(self.bucket, schluessel, str(ziel), ExtraArgs={"VersionId": kennung})

    def schluessel(self, vorsatz: str) -> set[str]:
        seiten = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=vorsatz
        )
        return {eintrag["Key"] for seite in seiten for eintrag in seite.get("Contents", [])}

    def inhalte(self, vorsatz: str) -> dict[str, bytes]:
        """Liest nur neu, was sich seit dem letzten Mal geändert hat.

        Beim Auflisten nennt der Speicher zu jedem Objekt die Kennung seines Inhalts. Die
        Lebenszeichen und Meldungen, die jede Seite braucht, kosten so eine Anfrage statt
        einer je Objekt.
        """
        seiten = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=vorsatz
        )
        bisher = self._gelesen.get(vorsatz, {})
        jetzt: dict[str, tuple[str, bytes]] = {}
        for seite in seiten:
            for eintrag in seite.get("Contents", []):
                schluessel, kennung = eintrag["Key"], eintrag["ETag"]
                bekannt = bisher.get(schluessel)
                if bekannt is not None and bekannt[0] == kennung:
                    jetzt[schluessel] = bekannt
                elif (inhalt := self.lies(schluessel)) is not None:
                    jetzt[schluessel] = (kennung, inhalt)
        self._gelesen[vorsatz] = jetzt
        return {schluessel: inhalt for schluessel, (_, inhalt) in jetzt.items()}

    def schreibe(self, schluessel: str, inhalt: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=schluessel, Body=inhalt)

    def lies(self, schluessel: str) -> bytes | None:
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=schluessel)["Body"].read()
        except ClientError as fehler:
            if fehler.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
                return None
            raise

    def stuecke(self, schluessel: str, kennung: str) -> Iterator[bytes]:
        inhalt = self.s3.get_object(Bucket=self.bucket, Key=schluessel, VersionId=kennung)["Body"]
        yield from inhalt.iter_chunks(1024 * 1024)

    def loesche_alte_fassungen(self, vorsatz: str, vor: datetime) -> int:
        """Löscht Fassungen unter dem Vorsatz, die nicht die jüngste sind und älter als vor.

        Nur für Lebenszeichen: Messdateien und alles andere behalten jede Fassung.
        """
        if vorsatz not in NUR_JUENGSTE:
            raise ValueError(f"Unter {vorsatz} bleiben alle Fassungen")
        alte: list[ObjectIdentifierTypeDef] = [
            {"Key": eintrag["Key"], "VersionId": eintrag["VersionId"]}
            for seite in self.s3.get_paginator("list_object_versions").paginate(
                Bucket=self.bucket, Prefix=vorsatz
            )
            for eintrag in seite.get("Versions", [])
            if not eintrag["IsLatest"] and eintrag["LastModified"] < vor
        ]
        for teil in batched(alte, JE_LOESCHUNG, strict=False):
            self.s3.delete_objects(
                Bucket=self.bucket, Delete={"Objects": list(teil), "Quiet": True}
            )
        return len(alte)

    def entferne_loeschvermerk(self, schluessel: str) -> bool:
        seiten = self.s3.get_paginator("list_object_versions").paginate(
            Bucket=self.bucket, Prefix=schluessel
        )
        for seite in seiten:
            for vermerk in seite.get("DeleteMarkers", []):
                if vermerk["Key"] == schluessel and vermerk["IsLatest"]:
                    self.s3.delete_object(
                        Bucket=self.bucket, Key=schluessel, VersionId=vermerk["VersionId"]
                    )
                    return True
        return False
