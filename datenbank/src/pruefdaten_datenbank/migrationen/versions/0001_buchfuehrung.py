"""Buchführung der Messdateien, normalisiert

Angewendete Migrationen werden nie geändert. Umbauten laufen in zwei Schritten:
erst erweitern, später abbauen.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA buch")
    op.create_table(
        "pruefstand",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("messprogramm", sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pruefstand")),
        sa.UniqueConstraint("name", name=op.f("uq_pruefstand_name")),
        schema="buch",
    )
    op.create_table(
        "versuch",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("pruefstand_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("auftrag", sa.String(length=50), nullable=True),
        sa.Column("projekt", sa.String(length=50), nullable=True),
        sa.Column("pruefling", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(
            ["pruefstand_id"],
            ["buch.pruefstand.id"],
            name=op.f("fk_versuch_pruefstand_id_pruefstand"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_versuch")),
        sa.UniqueConstraint("pruefstand_id", "name", name=op.f("uq_versuch_pruefstand_id_name")),
        schema="buch",
    )
    op.create_table(
        "datei",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("schluessel", sa.String(length=400), nullable=False),
        sa.Column("pruefstand_id", sa.BigInteger(), nullable=False),
        sa.Column("versuch_id", sa.BigInteger(), nullable=True),
        sa.Column("lastzyklus", sa.Integer(), nullable=True),
        sa.Column("startzeit", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="eingegangen", nullable=False),
        sa.Column("quarantaene_grund", sa.String(), nullable=True),
        sa.Column(
            "eingegangen_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('eingegangen', 'geprueft', 'quarantaene', 'abgebrochen')",
            name=op.f("ck_datei_status"),
        ),
        sa.CheckConstraint(
            "deleted = (deleted_at IS NOT NULL)", name=op.f("ck_datei_loeschvermerk")
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_id"],
            ["buch.pruefstand.id"],
            name=op.f("fk_datei_pruefstand_id_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_id"], ["buch.versuch.id"], name=op.f("fk_datei_versuch_id_versuch")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datei")),
        sa.UniqueConstraint("schluessel", name=op.f("uq_datei_schluessel")),
        schema="buch",
    )
    op.create_index(op.f("ix_datei_status"), "datei", ["status"], unique=False, schema="buch")
    op.create_index(
        op.f("ix_datei_versuch_id"), "datei", ["versuch_id"], unique=False, schema="buch"
    )
    op.create_table(
        "ereignis",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("datei_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "zeit", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("status_alt", sa.String(length=20), nullable=True),
        sa.Column("status_neu", sa.String(length=20), nullable=False),
        sa.Column("grund", sa.String(), nullable=True),
        sa.Column("wer", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(
            ["datei_id"], ["buch.datei.id"], name=op.f("fk_ereignis_datei_id_datei")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ereignis")),
        schema="buch",
    )
    op.create_index(
        op.f("ix_ereignis_datei_id"), "ereignis", ["datei_id"], unique=False, schema="buch"
    )
    op.create_table(
        "fassung",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("datei_id", sa.BigInteger(), nullable=False),
        sa.Column("nummer", sa.Integer(), nullable=False),
        sa.Column("speicher_fassung", sa.String(length=200), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("groesse_byte", sa.BigInteger(), nullable=False),
        sa.Column(
            "eingegangen_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("groesse_byte >= 0", name=op.f("ck_fassung_groesse")),
        sa.ForeignKeyConstraint(
            ["datei_id"], ["buch.datei.id"], name=op.f("fk_fassung_datei_id_datei")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fassung")),
        sa.UniqueConstraint("datei_id", "nummer", name=op.f("uq_fassung_datei_id_nummer")),
        sa.UniqueConstraint(
            "datei_id", "speicher_fassung", name=op.f("uq_fassung_datei_id_speicher_fassung")
        ),
        schema="buch",
    )


def downgrade() -> None:
    op.drop_table("fassung", schema="buch")
    op.drop_index(op.f("ix_ereignis_datei_id"), table_name="ereignis", schema="buch")
    op.drop_table("ereignis", schema="buch")
    op.drop_index(op.f("ix_datei_versuch_id"), table_name="datei", schema="buch")
    op.drop_index(op.f("ix_datei_status"), table_name="datei", schema="buch")
    op.drop_table("datei", schema="buch")
    op.drop_table("versuch", schema="buch")
    op.drop_table("pruefstand", schema="buch")
    op.execute("DROP SCHEMA buch")
