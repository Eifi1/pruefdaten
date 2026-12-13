"""Legt die Datenbank an, in der Dagster seine Läufe aufzeichnet. Mehrfach ausführbar.

Die Adresse steht in STEUERUNG_DB. Die Datenbank ist getrennt von der Buchführung: Was
Dagster über Läufe weiss, lässt sich wegwerfen, ohne dass eine Messdatei betroffen ist.
"""

import os

from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError


def lege_an(adresse: str) -> bool:
    """True, wenn die Datenbank neu angelegt wurde."""
    ziel = make_url(adresse)
    verwaltung = create_engine(
        ziel.set(drivername="postgresql+psycopg", database="postgres"),
        isolation_level="AUTOCOMMIT",
    )
    try:
        with verwaltung.connect() as verbindung:
            vorhanden = verbindung.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": ziel.database}
            ).first()
            if vorhanden:
                return False
            try:
                verbindung.execute(text(f'CREATE DATABASE "{ziel.database}"'))
            except ProgrammingError:
                return False  # ein anderer Dienst war gleichzeitig schneller
            return True
    finally:
        verwaltung.dispose()


def main() -> None:
    adresse = os.environ.get("STEUERUNG_DB")
    if not adresse:
        raise SystemExit("STEUERUNG_DB ist nicht gesetzt")
    neu = lege_an(adresse)
    print(f"Datenbank der Steuerung {'angelegt' if neu else 'ist vorhanden'}")
