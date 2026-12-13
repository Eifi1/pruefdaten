"""Protokoll des Abgleichs, letzter Fehler je Datei

Zwei Dinge standen bisher nur in der Ausgabe eines Befehls: was ein Abgleich gefunden hat
und warum das Verarbeiten einer Datei technisch gescheitert ist. Beides gehört in die
Buchführung, damit die Oberfläche es zeigen kann.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.add_column("datei", sa.Column("fehler", sa.String(), nullable=True), schema="buch")
    op.add_column(
        "datei", sa.Column("fehler_am", sa.DateTime(timezone=True), nullable=True), schema="buch"
    )
    op.add_column(
        "datei",
        sa.Column("fehlversuche", sa.Integer(), server_default=sa.text("0"), nullable=False),
        schema="buch",
    )
    op.create_table(
        "abgleich",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "zeit", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("wer", sa.String(length=100), nullable=False),
        sa.Column("vorsatz", sa.String(length=400), nullable=False),
        sa.Column("nachverbucht", sa.Integer(), nullable=False),
        sa.Column("nachquittiert", sa.Integer(), nullable=False),
        sa.Column("fehlt_im_speicher", sa.Integer(), nullable=False),
        sa.Column("wieder_da", sa.Integer(), nullable=False),
        sa.Column("schluessel", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_abgleich")),
        schema="buch",
    )
    op.create_index(op.f("ix_abgleich_zeit"), "abgleich", ["zeit"], unique=False, schema="buch")


def downgrade() -> None:
    op.drop_index(op.f("ix_abgleich_zeit"), table_name="abgleich", schema="buch")
    op.drop_table("abgleich", schema="buch")
    op.drop_column("datei", "fehlversuche", schema="buch")
    op.drop_column("datei", "fehler_am", schema="buch")
    op.drop_column("datei", "fehler", schema="buch")
