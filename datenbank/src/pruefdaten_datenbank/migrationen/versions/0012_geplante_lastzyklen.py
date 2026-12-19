"""Geplante Lastzyklen

Ein Dauerlauf hat eine geplante Länge. Das Messprogramm schreibt sie in den Dateikopf, der
Versuch übernimmt sie mit der ersten Datei, die sie nennt. Damit lassen sich Fortschritt und
voraussichtliches Ende eines laufenden Profils zeigen.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.add_column("versuch", sa.Column("lastzyklen_geplant", sa.Integer()), schema="buch")


def downgrade() -> None:
    op.drop_column("versuch", "lastzyklen_geplant", schema="buch")
