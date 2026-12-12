"""Eine eigene, leere Datenbank je Test auf dem Server der lokalen Umgebung."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, make_url, text

from pruefdaten_datenbank.verbindung import adresse


@contextmanager
def neue_datenbank() -> Iterator[str]:
    """Legt eine Datenbank an und gibt ihre Adresse. Am Ende wird sie wieder entfernt."""
    name = f"pruefung_{uuid.uuid4().hex[:12]}"
    verwaltung = create_engine(adresse(), isolation_level="AUTOCOMMIT")
    with verwaltung.connect() as verbindung:
        verbindung.execute(text(f"CREATE DATABASE {name}"))
    try:
        yield make_url(adresse()).set(database=name).render_as_string(hide_password=False)
    finally:
        with verwaltung.connect() as verbindung:
            verbindung.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        verwaltung.dispose()
