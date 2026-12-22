"""Vergleichsberichte mit Fassungen und Freigabe

Ein abgelegter Vergleich nennt seine Dauerläufe in ihrer Reihenfolge, der erste ist der
Bezug. Seine Fassungen stehen neben denen der Einzelberichte in «pruefbericht»: Für beide
gelten dieselben Regeln der Freigabe.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    op.create_table(
        "vergleich",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("nummer", sa.Integer(), nullable=False),
        sa.Column(
            "angelegt_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("angelegt_von", sa.String(100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vergleich")),
        sa.UniqueConstraint("nummer", name=op.f("uq_vergleich_nummer")),
        schema="buch",
    )
    op.create_table(
        "vergleichslauf",
        sa.Column("vergleich_id", sa.BigInteger(), nullable=False),
        sa.Column("stelle", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("versuch_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["vergleich_id"],
            ["buch.vergleich.id"],
            name=op.f("fk_vergleichslauf_vergleich_id_vergleich"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_id"], ["buch.versuch.id"], name=op.f("fk_vergleichslauf_versuch_id_versuch")
        ),
        sa.PrimaryKeyConstraint("vergleich_id", "stelle", name=op.f("pk_vergleichslauf")),
        sa.UniqueConstraint(
            "vergleich_id", "versuch_id", name=op.f("uq_vergleichslauf_vergleich_id_versuch_id")
        ),
        schema="buch",
    )
    op.alter_column("pruefbericht", "versuch_id", nullable=True, schema="buch")
    op.add_column("pruefbericht", sa.Column("vergleich_id", sa.BigInteger()), schema="buch")
    op.create_foreign_key(
        op.f("fk_pruefbericht_vergleich_id_vergleich"),
        "pruefbericht",
        "vergleich",
        ["vergleich_id"],
        ["id"],
        source_schema="buch",
        referent_schema="buch",
    )
    op.create_unique_constraint(
        op.f("uq_pruefbericht_vergleich_id_nummer"),
        "pruefbericht",
        ["vergleich_id", "nummer"],
        schema="buch",
    )
    op.create_check_constraint(
        op.f("ck_pruefbericht_wozu"),
        "pruefbericht",
        "num_nonnulls(versuch_id, vergleich_id) = 1",
        schema="buch",
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.vergleich "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )


def downgrade() -> None:
    # Fassungen eines Vergleichs hätten danach keinen Platz mehr. Ihre PDF bleiben im Speicher
    op.execute("DELETE FROM buch.pruefbericht WHERE vergleich_id IS NOT NULL")
    op.drop_constraint(op.f("ck_pruefbericht_wozu"), "pruefbericht", schema="buch")
    op.drop_column("pruefbericht", "vergleich_id", schema="buch")
    op.alter_column("pruefbericht", "versuch_id", nullable=False, schema="buch")
    op.drop_table("vergleichslauf", schema="buch")
    op.drop_table("vergleich", schema="buch")
