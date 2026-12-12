"""${message}

Angewendete Migrationen werden nie geändert. Umbauten laufen in zwei Schritten:
erst erweitern, später abbauen.
"""

import sqlalchemy as sa
from alembic import op

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
