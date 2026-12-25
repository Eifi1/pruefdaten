"""Alte Lebenszeichen

Jeder Durchlauf eines Übergabedienstes überschreibt sein Lebenszeichen, der Speicher
behält jede alte Fassung. Der Abgleich löscht die, die älter als einen Tag sind, und hält
fest, wie viele es waren.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.add_column(
        "abgleich",
        sa.Column("alte_lebenszeichen", sa.Integer(), nullable=False, server_default="0"),
        schema="buch",
    )


def downgrade() -> None:
    op.drop_column("abgleich", "alte_lebenszeichen", schema="buch")
