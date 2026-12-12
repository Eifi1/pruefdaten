"""Jeder Test bekommt eine eigene, leere Datenbank auf dem Server der lokalen Umgebung."""

import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, make_url, text

from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_datenbank.verbindung import adresse


@pytest.fixture
def leere_datenbank() -> Iterator[str]:
    name = f"pruefung_{uuid.uuid4().hex[:12]}"
    verwaltung = create_engine(adresse(), isolation_level="AUTOCOMMIT")
    with verwaltung.connect() as verbindung:
        verbindung.execute(text(f"CREATE DATABASE {name}"))
    yield make_url(adresse()).set(database=name).render_as_string(hide_password=False)
    with verwaltung.connect() as verbindung:
        verbindung.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    verwaltung.dispose()


@pytest.fixture
def datenbank(leere_datenbank: str) -> Iterator[Engine]:
    """Eine Datenbank auf dem neuesten Stand des Schemas."""
    auf_stand(leere_datenbank)
    motor = create_engine(leere_datenbank)
    yield motor
    motor.dispose()
