"""Was alle Tabellen teilen: Bereiche, Namen der Schlüssel, Spalten mit Zeit."""

from datetime import datetime

from sqlalchemy import DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

BUCH = "buch"
KENNWERTE = "kennwerte"

# Neben jedem Namen steht die Kennung der Person aus dem Anmeldedienst. Sie ändert sich nie und
# ist eindeutig, der Name ist es nicht. Leer bei Diensten und bei Einträgen von früher.
KENNUNG = 255  # so lang darf «sub» in OpenID Connect höchstens sein


class Basis(DeclarativeBase):
    # Feste Namen für Schlüssel und Bedingungen, damit Migrationen sie ansprechen können
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def zeitspalte(**mehr: object) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), **mehr)  # type: ignore[arg-type]
