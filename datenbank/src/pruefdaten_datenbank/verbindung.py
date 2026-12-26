"""Zugang zur Datenbank. Die Adresse kommt aus PRUEFDATEN_DB, sonst gilt die lokale Entwicklung."""

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

LOKAL = "postgresql+psycopg://pruefdaten:nur-lokal@localhost:5432/pruefdaten"

# Woher eine Funktion ihre Sitzungen nimmt, wenn sie selbst bestimmt, wann gebucht wird
type Sitzungen = sessionmaker[Session]


def adresse() -> str:
    return os.environ.get("PRUEFDATEN_DB", LOKAL)


def motor(ziel: str | None = None) -> Engine:
    return create_engine(ziel or adresse())


def sitzungen_zu(ziel: Engine) -> Sitzungen:
    """Gelesenes gilt nach dem Buchen weiter: Es wird noch angezeigt oder gemeldet."""
    return sessionmaker(ziel, expire_on_commit=False)


def adresse_von(sitzungen: Sitzungen) -> str:
    """Die Adresse der Datenbank, zu der diese Sitzungen gehören, mit Zugangsdaten."""
    with sitzungen() as sitzung:
        return sitzung.get_bind().engine.url.render_as_string(hide_password=False)
