"""Zugang zur Datenbank. Die Adresse kommt aus PRUEFDATEN_DB, sonst gilt die lokale Entwicklung."""

import os

from sqlalchemy import Engine, create_engine

LOKAL = "postgresql+psycopg://pruefdaten:nur-lokal@localhost:5432/pruefdaten"


def adresse() -> str:
    return os.environ.get("PRUEFDATEN_DB", LOKAL)


def motor(ziel: str | None = None) -> Engine:
    return create_engine(ziel or adresse())
