"""Pflege in der Oberfläche

Auftrag, Projekt, Prüfling und die geplante Länge eines Versuchs lassen sich in der
Oberfläche berichtigen, ebenso die Grenzen der Regelgüte je Versuch. Jede Änderung steht
mit Zeit, Person, altem und neuem Wert in «versuch_aenderung». Ohne eigene Grenze gilt die
aus dem Verzeichnis der Fachlogik.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.create_table(
        "versuch_aenderung",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("versuch_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "zeit", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("wer", sa.String(100), nullable=False),
        sa.Column("feld", sa.String(80), nullable=False),
        sa.Column("alt", sa.String()),
        sa.Column("neu", sa.String()),
        sa.ForeignKeyConstraint(
            ["versuch_id"],
            ["buch.versuch.id"],
            name=op.f("fk_versuch_aenderung_versuch_id_versuch"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_versuch_aenderung")),
        schema="buch",
    )
    op.create_index(
        op.f("ix_versuch_aenderung_versuch_id"),
        "versuch_aenderung",
        ["versuch_id"],
        unique=False,
        schema="buch",
    )
    op.create_table(
        "grenze",
        sa.Column("versuch_id", sa.BigInteger(), nullable=False),
        sa.Column("regelkreis", sa.String(50), nullable=False),
        sa.Column("r2_mindestens", sa.Float(), nullable=False),
        sa.Column("abweichung_hoechstens", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["versuch_id"], ["buch.versuch.id"], name=op.f("fk_grenze_versuch_id_versuch")
        ),
        sa.PrimaryKeyConstraint("versuch_id", "regelkreis", name=op.f("pk_grenze")),
        schema="buch",
    )
    for tabelle in ("buch.versuch_aenderung", "buch.grenze"):
        op.execute(
            f"CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON {tabelle} "
            "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
        )


def downgrade() -> None:
    op.drop_table("grenze", schema="buch")
    op.drop_index(
        op.f("ix_versuch_aenderung_versuch_id"), table_name="versuch_aenderung", schema="buch"
    )
    op.drop_table("versuch_aenderung", schema="buch")
