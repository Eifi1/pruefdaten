"""Eine eigene, leere Datenbank je Test auf dem Server der lokalen Umgebung."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, create_engine, make_url, text

from pruefdaten_datenbank.verbindung import adresse


def entferne_datenbank(verbindung: Connection, name: str) -> None:
    """Entfernt die Datenbank, auch wenn noch Verbindungen offen sind.

    Nicht mit DROP DATABASE … WITH (FORCE): Das will auch die automatische Wartung beenden,
    wenn sie dort gerade läuft, und das darf nur ein Superuser. Ohne FORCE hält der Server
    sie selbst an, dafür sind die eigenen Verbindungen vorher zu trennen.
    """
    verbindung.execute(
        text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = :name AND usename = current_user"
        ),
        {"name": name},
    )
    verbindung.execute(text(f"DROP DATABASE {name}"))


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
            entferne_datenbank(verbindung, name)
        verwaltung.dispose()
