"""Untersuchung in Schritten

Jeder Lauf der Untersuchung einer Fassung bekommt eine Zeile: wann er begann, wann Laden,
Erkennen, Vereinheitlichen und Rechnen fertig waren, wie er endete und in welchem Schritt
er anhielt. Eine Zeile ohne Ende ist ein Lauf, der gerade läuft. So zeigt die Oberfläche,
ob eine Datei untersucht wird oder noch wartet, und wo sie stehen blieb.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    zeit = sa.DateTime(timezone=True)
    op.create_table(
        "untersuchung",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("datei_id", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(30), nullable=False),
        sa.Column("begonnen_am", zeit, server_default=sa.text("now()"), nullable=False),
        sa.Column("geladen_am", zeit),
        sa.Column("erkannt_am", zeit),
        sa.Column("vereinheitlicht_am", zeit),
        sa.Column("gerechnet_am", zeit),
        sa.Column("beendet_am", zeit),
        sa.Column("ergebnis", sa.String(20)),
        sa.Column("schritt", sa.String(20)),
        sa.Column("grund", sa.String()),
        sa.ForeignKeyConstraint(
            ["datei_id"], ["buch.datei.id"], name=op.f("fk_untersuchung_datei_id_datei")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_untersuchung")),
        schema="buch",
    )
    op.create_index(
        op.f("ix_untersuchung_datei_id"), "untersuchung", ["datei_id"], unique=False, schema="buch"
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.untersuchung "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_untersuchung_datei_id"), table_name="untersuchung", schema="buch")
    op.drop_table("untersuchung", schema="buch")
