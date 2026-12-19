"""Fertig seit

Der Übergabedienst gibt jeder Messdatei mit, seit wann sie fertig auf dem Messrechner lag.
Die Fassung trägt das. So ist zu sehen, wie lange eine Datei nach der Messung auf das
Hochladen wartete, etwa weil das Netz fehlte.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.add_column("fassung", sa.Column("fertig_am", sa.DateTime(timezone=True)), schema="buch")


def downgrade() -> None:
    op.drop_column("fassung", "fertig_am", schema="buch")
