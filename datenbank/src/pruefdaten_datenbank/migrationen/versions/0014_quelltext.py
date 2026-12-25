"""Quelltext der Rechenvorschrift

Jede Version legt beim ersten Rechnen ihren Quelltext ab und wo darin welcher Kennwert
entsteht. So lässt sich in der Oberfläche nachlesen, wie eine Version rechnet, auch wenn
längst eine neuere installiert ist, und zwei Versionen lassen sich vergleichen.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.add_column("rechenvorschrift", sa.Column("quelltext", JSONB()), schema="kennwerte")
    op.add_column("rechenvorschrift", sa.Column("stellen", JSONB()), schema="kennwerte")
    op.add_column(
        "rechenvorschrift",
        sa.Column("quelltext_am", sa.DateTime(timezone=True)),
        schema="kennwerte",
    )


def downgrade() -> None:
    for spalte in ("quelltext_am", "stellen", "quelltext"):
        op.drop_column("rechenvorschrift", spalte, schema="kennwerte")
