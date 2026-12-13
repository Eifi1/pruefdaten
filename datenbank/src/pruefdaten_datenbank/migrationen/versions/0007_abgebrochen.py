"""Fassung eines abgebrochenen Laufs

Eine liegen gebliebene Messung kann das Labor als abgebrochen übergeben lassen. Die Fassung
trägt dann dieses Kennzeichen. Für sie gibt es eine Vorschau, aber keine Kennwerte: Ein
halber Lastzyklus würde den Verlauf eines Dauerlaufs verfälschen.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.add_column(
        "fassung",
        sa.Column("abgebrochen", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="buch",
    )


def downgrade() -> None:
    op.drop_column("fassung", "abgebrochen", schema="buch")
