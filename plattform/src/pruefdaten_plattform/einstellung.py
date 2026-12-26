"""Woher die Plattform Datenbank und Speicher nimmt: aus der Umgebung.

  PRUEFDATEN_DB        Adresse der Datenbank
  SPEICHER_ENDPUNKT    Adresse des Objektspeichers
  SPEICHER_BUCKET      Name des Buckets (pruefdaten)
  SPEICHER_ZUGANG      Zugangskennung
  SPEICHER_GEHEIMNIS   Geheimnis dazu

Für die lokale Umgebung stehen die Werte in infra/lokal.env.
"""

import os

from pruefdaten_datenbank.verbindung import Sitzungen, motor, sitzungen_zu
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.zugriff import Zugriff

BUCKET = "pruefdaten"


def _aus_der_umgebung(name: str) -> str:
    wert = os.environ.get(name)
    if not wert:
        raise SystemExit(
            f"{name} ist nicht gesetzt. Für die lokale Umgebung: "
            "uv run --env-file infra/lokal.env plattform …"
        )
    return wert


def bucket() -> str:
    return os.environ.get("SPEICHER_BUCKET", BUCKET)


def speicher() -> S3Speicher:
    return S3Speicher(
        endpunkt=_aus_der_umgebung("SPEICHER_ENDPUNKT"),
        bucket=bucket(),
        zugang=_aus_der_umgebung("SPEICHER_ZUGANG"),
        geheimnis=_aus_der_umgebung("SPEICHER_GEHEIMNIS"),
    )


def sitzungen() -> Sitzungen:
    return sitzungen_zu(motor())


def zugriff() -> Zugriff:
    return Zugriff(sitzungen(), speicher())
