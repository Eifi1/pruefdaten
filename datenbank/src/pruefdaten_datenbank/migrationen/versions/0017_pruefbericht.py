"""Prüfberichte je Dauerlauf

Je Versuch die Fassungen seines Prüfberichts: worauf sie beruhen, wer sie erstellt und wer
sie freigegeben hat. Daten, Satzvorlage und PDF liegen im Speicher unter «pruefberichte/».

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    op.create_table(
        "pruefbericht",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("versuch_id", sa.BigInteger(), nullable=False),
        sa.Column("nummer", sa.Integer(), nullable=False),
        sa.Column("grundlage", sa.String(64), nullable=False),
        sa.Column("vorlage", sa.String(20), nullable=False),
        sa.Column(
            "erstellt_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("erstellt_von", sa.String(100), nullable=False),
        sa.Column("freigegeben_am", sa.DateTime(timezone=True)),
        sa.Column("freigegeben_von", sa.String(100)),
        sa.Column("bemerkung", sa.String()),
        sa.Column("sha256", sa.String(64)),
        sa.CheckConstraint(
            "(freigegeben_am IS NULL) = (freigegeben_von IS NULL) "
            "AND (freigegeben_am IS NULL) = (sha256 IS NULL)",
            name=op.f("ck_pruefbericht_freigabe"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_id"], ["buch.versuch.id"], name=op.f("fk_pruefbericht_versuch_id_versuch")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pruefbericht")),
        sa.UniqueConstraint("versuch_id", "nummer", name=op.f("uq_pruefbericht_versuch_id_nummer")),
        schema="buch",
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.pruefbericht "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )


def downgrade() -> None:
    op.drop_table("pruefbericht", schema="buch")
