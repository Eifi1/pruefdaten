"""Weitergabe von Berichten an Kunden

Hält fest, wer wann welche freigegebene Fassung bekommen hat. Gibt es später eine neue,
zeigt die Oberfläche, wer noch mit der alten arbeitet.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    op.create_table(
        "weitergabe",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("pruefbericht_id", sa.BigInteger(), nullable=False),
        sa.Column("empfaenger", sa.String(200), nullable=False),
        sa.Column("art", sa.String(20), nullable=False),
        sa.Column("am", sa.Date(), nullable=False),
        sa.Column("bemerkung", sa.String()),
        sa.Column(
            "erfasst_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("erfasst_von", sa.String(100), nullable=False),
        sa.CheckConstraint(
            "art IN ('weitergegeben', 'nicht_noetig')", name=op.f("ck_weitergabe_art")
        ),
        sa.CheckConstraint(
            "art = 'weitergegeben' OR bemerkung IS NOT NULL", name=op.f("ck_weitergabe_grund")
        ),
        sa.ForeignKeyConstraint(
            ["pruefbericht_id"],
            ["buch.pruefbericht.id"],
            name=op.f("fk_weitergabe_pruefbericht_id_pruefbericht"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weitergabe")),
        schema="buch",
    )
    op.create_index(
        op.f("ix_weitergabe_pruefbericht_id"), "weitergabe", ["pruefbericht_id"], schema="buch"
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.weitergabe "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )


def downgrade() -> None:
    op.drop_table("weitergabe", schema="buch")
