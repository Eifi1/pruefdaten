"""Eine eigene Datenbank je Test auf dem Server der lokalen Umgebung."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from infra.datenbank import entferne_datenbank
from sqlalchemy import NullPool, create_engine, make_url, text

from pruefdaten_datenbank.verbindung import adresse


@contextmanager
def neue_datenbank(vorlage: str | None = None) -> Iterator[str]:
    """Legt eine Datenbank an und gibt ihre Adresse. Am Ende wird sie wieder entfernt.

    Mit der Adresse einer Vorlage entsteht eine Kopie von ihr. Das geht schneller als alle
    Migrationen, aber nur, solange niemand mit der Vorlage verbunden ist.
    """
    name = f"pruefung_{uuid.uuid4().hex[:12]}"
    nach = f" TEMPLATE {make_url(vorlage).database}" if vorlage else ""
    verwaltung = create_engine(adresse(), isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with verwaltung.connect() as verbindung:
        verbindung.execute(text(f"CREATE DATABASE {name}{nach}"))
    try:
        yield make_url(adresse()).set(database=name).render_as_string(hide_password=False)
    finally:
        with verwaltung.connect() as verbindung:
            entferne_datenbank(verbindung, name)
