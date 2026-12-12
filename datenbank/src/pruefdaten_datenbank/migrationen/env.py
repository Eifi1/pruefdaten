"""Verbindet Alembic mit Modell und Datenbank."""

from alembic import context
from sqlalchemy import create_engine

from pruefdaten_datenbank.migrieren import nur_eigene_bereiche
from pruefdaten_datenbank.modelle import Basis
from pruefdaten_datenbank.verbindung import adresse


def ausfuehren() -> None:
    ziel = context.config.attributes.get("adresse") or adresse()
    with create_engine(ziel).connect() as verbindung:
        context.configure(
            connection=verbindung,
            target_metadata=Basis.metadata,
            include_schemas=True,
            include_name=nur_eigene_bereiche,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


ausfuehren()
