"""Jeder Test bekommt eine eigene, leere Datenbank auf dem Server der lokalen Umgebung."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine
from testhilfen.datenbank import neue_datenbank

from pruefdaten_datenbank.migrieren import auf_stand


@pytest.fixture
def leere_datenbank() -> Iterator[str]:
    with neue_datenbank() as ziel:
        yield ziel


@pytest.fixture
def datenbank(leere_datenbank: str) -> Iterator[Engine]:
    """Eine Datenbank auf dem neuesten Stand des Schemas."""
    auf_stand(leere_datenbank)
    motor = create_engine(leere_datenbank)
    yield motor
    motor.dispose()
