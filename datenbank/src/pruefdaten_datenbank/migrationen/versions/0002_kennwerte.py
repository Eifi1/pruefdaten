"""Kennwerte als Sternschema: Dimensionen und Fakten

Angewendete Migrationen werden nie geändert. Umbauten laufen in zwei Schritten:
erst erweitern, später abbauen.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("CREATE SCHEMA kennwerte")
    op.create_table(
        "dim_datum",
        sa.Column("datum_key", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("datum", sa.Date(), nullable=False),
        sa.Column("jahr", sa.Integer(), nullable=False),
        sa.Column("quartal", sa.Integer(), nullable=False),
        sa.Column("monat", sa.Integer(), nullable=False),
        sa.Column("kalenderwoche", sa.Integer(), nullable=False),
        sa.Column("kw_jahr", sa.Integer(), nullable=False),
        sa.Column("wochentag", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("datum_key", name=op.f("pk_dim_datum")),
        sa.UniqueConstraint("datum", name=op.f("uq_dim_datum_datum")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_kanal",
        sa.Column("kanal_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("signal", sa.String(length=50), nullable=False),
        sa.Column("messgroesse", sa.String(length=50), nullable=False),
        sa.Column("einheit", sa.String(length=20), nullable=False),
        sa.Column("rolle", sa.String(length=10), nullable=True),
        sa.Column("art", sa.String(length=10), server_default="gemessen", nullable=False),
        sa.CheckConstraint("art IN ('gemessen', 'berechnet')", name=op.f("ck_dim_kanal_art")),
        sa.CheckConstraint("rolle IN ('soll', 'ist')", name=op.f("ck_dim_kanal_rolle")),
        sa.PrimaryKeyConstraint("kanal_key", name=op.f("pk_dim_kanal")),
        sa.UniqueConstraint("signal", name=op.f("uq_dim_kanal_signal")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_kennwertart",
        sa.Column("kennwertart_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("beschreibung", sa.String(), nullable=True),
        sa.Column("einheit", sa.String(length=20), nullable=True),
        sa.PrimaryKeyConstraint("kennwertart_key", name=op.f("pk_dim_kennwertart")),
        sa.UniqueConstraint("name", name=op.f("uq_dim_kennwertart_name")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_klasse",
        sa.Column("klasse_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("messgroesse", sa.String(length=50), nullable=False),
        sa.Column("grenzen_fassung", sa.Integer(), nullable=False),
        sa.Column("nummer", sa.Integer(), nullable=False),
        sa.Column("untergrenze", sa.Double(), nullable=False),
        sa.Column("obergrenze", sa.Double(), nullable=False),
        sa.Column("einheit", sa.String(length=20), nullable=False),
        sa.CheckConstraint("obergrenze > untergrenze", name=op.f("ck_dim_klasse_grenzen")),
        sa.PrimaryKeyConstraint("klasse_key", name=op.f("pk_dim_klasse")),
        sa.UniqueConstraint(
            "messgroesse",
            "grenzen_fassung",
            "nummer",
            name=op.f("uq_dim_klasse_messgroesse_grenzen_fassung_nummer"),
        ),
        schema="kennwerte",
    )
    op.create_table(
        "dim_messdatei",
        sa.Column("messdatei_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("buch_id", sa.BigInteger(), nullable=False),
        sa.Column("schluessel", sa.String(length=400), nullable=False),
        sa.Column("lastzyklus", sa.Integer(), nullable=True),
        sa.Column("startzeit", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gueltige_fassung", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("messdatei_key", name=op.f("pk_dim_messdatei")),
        sa.UniqueConstraint("buch_id", name=op.f("uq_dim_messdatei_buch_id")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_pruefstand",
        sa.Column("pruefstand_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("buch_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("messprogramm", sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint("pruefstand_key", name=op.f("pk_dim_pruefstand")),
        sa.UniqueConstraint("buch_id", name=op.f("uq_dim_pruefstand_buch_id")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_regelkreis",
        sa.Column("regelkreis_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("soll_signal", sa.String(length=50), nullable=False),
        sa.Column("ist_signal", sa.String(length=50), nullable=False),
        sa.Column("einheit", sa.String(length=20), nullable=False),
        sa.PrimaryKeyConstraint("regelkreis_key", name=op.f("pk_dim_regelkreis")),
        sa.UniqueConstraint("name", name=op.f("uq_dim_regelkreis_name")),
        schema="kennwerte",
    )
    op.create_table(
        "dim_versuch",
        sa.Column("versuch_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("buch_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("auftrag", sa.String(length=50), nullable=True),
        sa.Column("projekt", sa.String(length=50), nullable=True),
        sa.Column("pruefling", sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint("versuch_key", name=op.f("pk_dim_versuch")),
        sa.UniqueConstraint("buch_id", name=op.f("uq_dim_versuch_buch_id")),
        schema="kennwerte",
    )
    op.create_table(
        "rechenvorschrift",
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("freigegeben_am", sa.DateTime(timezone=True), nullable=True),
        sa.Column("freigegeben_von", sa.String(length=100), nullable=True),
        sa.Column("bemerkung", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("version", name=op.f("pk_rechenvorschrift")),
        schema="kennwerte",
    )
    op.create_table(
        "fakt_kennwert_datei",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("pruefstand_key", sa.BigInteger(), nullable=False),
        sa.Column("versuch_key", sa.BigInteger(), nullable=False),
        sa.Column("datum_key", sa.Integer(), nullable=False),
        sa.Column("dauer_s", sa.Double(), nullable=False),
        sa.Column("abtastrate_hz", sa.Double(), nullable=False),
        sa.Column("anzahl_schwingspiele", sa.Integer(), nullable=True),
        sa.Column("steifigkeit_n_je_mm", sa.Double(), nullable=True),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["datum_key"],
            ["kennwerte.dim_datum.datum_key"],
            name=op.f("fk_fakt_kennwert_datei_datum_key_dim_datum"),
        ),
        sa.ForeignKeyConstraint(
            ["messdatei_key"],
            ["kennwerte.dim_messdatei.messdatei_key"],
            name=op.f("fk_fakt_kennwert_datei_messdatei_key_dim_messdatei"),
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_key"],
            ["kennwerte.dim_pruefstand.pruefstand_key"],
            name=op.f("fk_fakt_kennwert_datei_pruefstand_key_dim_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["version"],
            ["kennwerte.rechenvorschrift.version"],
            name=op.f("fk_fakt_kennwert_datei_version_rechenvorschrift"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_key"],
            ["kennwerte.dim_versuch.versuch_key"],
            name=op.f("fk_fakt_kennwert_datei_versuch_key_dim_versuch"),
        ),
        sa.PrimaryKeyConstraint(
            "messdatei_key", "fassung", "version", name=op.f("pk_fakt_kennwert_datei")
        ),
        schema="kennwerte",
    )
    op.create_index(
        op.f("ix_fakt_kennwert_datei_versuch_key"),
        "fakt_kennwert_datei",
        ["versuch_key"],
        unique=False,
        schema="kennwerte",
    )
    op.create_table(
        "fakt_kennwert_kanal",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("kanal_key", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("pruefstand_key", sa.BigInteger(), nullable=False),
        sa.Column("versuch_key", sa.BigInteger(), nullable=False),
        sa.Column("datum_key", sa.Integer(), nullable=False),
        sa.Column("minimum", sa.Double(), nullable=False),
        sa.Column("maximum", sa.Double(), nullable=False),
        sa.Column("mittelwert", sa.Double(), nullable=False),
        sa.Column("anzahl_werte", sa.BigInteger(), nullable=False),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["datum_key"],
            ["kennwerte.dim_datum.datum_key"],
            name=op.f("fk_fakt_kennwert_kanal_datum_key_dim_datum"),
        ),
        sa.ForeignKeyConstraint(
            ["kanal_key"],
            ["kennwerte.dim_kanal.kanal_key"],
            name=op.f("fk_fakt_kennwert_kanal_kanal_key_dim_kanal"),
        ),
        sa.ForeignKeyConstraint(
            ["messdatei_key"],
            ["kennwerte.dim_messdatei.messdatei_key"],
            name=op.f("fk_fakt_kennwert_kanal_messdatei_key_dim_messdatei"),
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_key"],
            ["kennwerte.dim_pruefstand.pruefstand_key"],
            name=op.f("fk_fakt_kennwert_kanal_pruefstand_key_dim_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["version"],
            ["kennwerte.rechenvorschrift.version"],
            name=op.f("fk_fakt_kennwert_kanal_version_rechenvorschrift"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_key"],
            ["kennwerte.dim_versuch.versuch_key"],
            name=op.f("fk_fakt_kennwert_kanal_versuch_key_dim_versuch"),
        ),
        sa.PrimaryKeyConstraint(
            "messdatei_key", "kanal_key", "fassung", "version", name=op.f("pk_fakt_kennwert_kanal")
        ),
        schema="kennwerte",
    )
    op.create_index(
        op.f("ix_fakt_kennwert_kanal_versuch_key"),
        "fakt_kennwert_kanal",
        ["versuch_key"],
        unique=False,
        schema="kennwerte",
    )
    op.create_table(
        "fakt_kennwert_zusatz",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("kanal_key", sa.BigInteger(), nullable=False),
        sa.Column("kennwertart_key", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("pruefstand_key", sa.BigInteger(), nullable=False),
        sa.Column("versuch_key", sa.BigInteger(), nullable=False),
        sa.Column("datum_key", sa.Integer(), nullable=False),
        sa.Column("wert", sa.Double(), nullable=False),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["datum_key"],
            ["kennwerte.dim_datum.datum_key"],
            name=op.f("fk_fakt_kennwert_zusatz_datum_key_dim_datum"),
        ),
        sa.ForeignKeyConstraint(
            ["kanal_key"],
            ["kennwerte.dim_kanal.kanal_key"],
            name=op.f("fk_fakt_kennwert_zusatz_kanal_key_dim_kanal"),
        ),
        sa.ForeignKeyConstraint(
            ["kennwertart_key"],
            ["kennwerte.dim_kennwertart.kennwertart_key"],
            name=op.f("fk_fakt_kennwert_zusatz_kennwertart_key_dim_kennwertart"),
        ),
        sa.ForeignKeyConstraint(
            ["messdatei_key"],
            ["kennwerte.dim_messdatei.messdatei_key"],
            name=op.f("fk_fakt_kennwert_zusatz_messdatei_key_dim_messdatei"),
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_key"],
            ["kennwerte.dim_pruefstand.pruefstand_key"],
            name=op.f("fk_fakt_kennwert_zusatz_pruefstand_key_dim_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["version"],
            ["kennwerte.rechenvorschrift.version"],
            name=op.f("fk_fakt_kennwert_zusatz_version_rechenvorschrift"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_key"],
            ["kennwerte.dim_versuch.versuch_key"],
            name=op.f("fk_fakt_kennwert_zusatz_versuch_key_dim_versuch"),
        ),
        sa.PrimaryKeyConstraint(
            "messdatei_key",
            "kanal_key",
            "kennwertart_key",
            "fassung",
            "version",
            name=op.f("pk_fakt_kennwert_zusatz"),
        ),
        schema="kennwerte",
    )
    op.create_index(
        op.f("ix_fakt_kennwert_zusatz_versuch_key"),
        "fakt_kennwert_zusatz",
        ["versuch_key"],
        unique=False,
        schema="kennwerte",
    )
    op.create_table(
        "fakt_kollektiv",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("kanal_key", sa.BigInteger(), nullable=False),
        sa.Column("klasse_key", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("pruefstand_key", sa.BigInteger(), nullable=False),
        sa.Column("versuch_key", sa.BigInteger(), nullable=False),
        sa.Column("datum_key", sa.Integer(), nullable=False),
        sa.Column("anzahl_schwingspiele", sa.BigInteger(), nullable=False),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["datum_key"],
            ["kennwerte.dim_datum.datum_key"],
            name=op.f("fk_fakt_kollektiv_datum_key_dim_datum"),
        ),
        sa.ForeignKeyConstraint(
            ["kanal_key"],
            ["kennwerte.dim_kanal.kanal_key"],
            name=op.f("fk_fakt_kollektiv_kanal_key_dim_kanal"),
        ),
        sa.ForeignKeyConstraint(
            ["klasse_key"],
            ["kennwerte.dim_klasse.klasse_key"],
            name=op.f("fk_fakt_kollektiv_klasse_key_dim_klasse"),
        ),
        sa.ForeignKeyConstraint(
            ["messdatei_key"],
            ["kennwerte.dim_messdatei.messdatei_key"],
            name=op.f("fk_fakt_kollektiv_messdatei_key_dim_messdatei"),
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_key"],
            ["kennwerte.dim_pruefstand.pruefstand_key"],
            name=op.f("fk_fakt_kollektiv_pruefstand_key_dim_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["version"],
            ["kennwerte.rechenvorschrift.version"],
            name=op.f("fk_fakt_kollektiv_version_rechenvorschrift"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_key"],
            ["kennwerte.dim_versuch.versuch_key"],
            name=op.f("fk_fakt_kollektiv_versuch_key_dim_versuch"),
        ),
        sa.PrimaryKeyConstraint(
            "messdatei_key",
            "kanal_key",
            "klasse_key",
            "fassung",
            "version",
            name=op.f("pk_fakt_kollektiv"),
        ),
        schema="kennwerte",
    )
    op.create_index(
        op.f("ix_fakt_kollektiv_versuch_key"),
        "fakt_kollektiv",
        ["versuch_key"],
        unique=False,
        schema="kennwerte",
    )
    op.create_table(
        "fakt_regelguete",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("regelkreis_key", sa.BigInteger(), nullable=False),
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=30), nullable=False),
        sa.Column("pruefstand_key", sa.BigInteger(), nullable=False),
        sa.Column("versuch_key", sa.BigInteger(), nullable=False),
        sa.Column("datum_key", sa.Integer(), nullable=False),
        sa.Column("mae", sa.Double(), nullable=False),
        sa.Column("rmse", sa.Double(), nullable=False),
        sa.Column("groesste_abweichung", sa.Double(), nullable=False),
        sa.Column("r2", sa.Double(), nullable=True),
        sa.Column("anzahl_werte", sa.BigInteger(), nullable=False),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["datum_key"],
            ["kennwerte.dim_datum.datum_key"],
            name=op.f("fk_fakt_regelguete_datum_key_dim_datum"),
        ),
        sa.ForeignKeyConstraint(
            ["messdatei_key"],
            ["kennwerte.dim_messdatei.messdatei_key"],
            name=op.f("fk_fakt_regelguete_messdatei_key_dim_messdatei"),
        ),
        sa.ForeignKeyConstraint(
            ["pruefstand_key"],
            ["kennwerte.dim_pruefstand.pruefstand_key"],
            name=op.f("fk_fakt_regelguete_pruefstand_key_dim_pruefstand"),
        ),
        sa.ForeignKeyConstraint(
            ["regelkreis_key"],
            ["kennwerte.dim_regelkreis.regelkreis_key"],
            name=op.f("fk_fakt_regelguete_regelkreis_key_dim_regelkreis"),
        ),
        sa.ForeignKeyConstraint(
            ["version"],
            ["kennwerte.rechenvorschrift.version"],
            name=op.f("fk_fakt_regelguete_version_rechenvorschrift"),
        ),
        sa.ForeignKeyConstraint(
            ["versuch_key"],
            ["kennwerte.dim_versuch.versuch_key"],
            name=op.f("fk_fakt_regelguete_versuch_key_dim_versuch"),
        ),
        sa.PrimaryKeyConstraint(
            "messdatei_key", "regelkreis_key", "fassung", "version", name=op.f("pk_fakt_regelguete")
        ),
        schema="kennwerte",
    )
    op.create_index(
        op.f("ix_fakt_regelguete_versuch_key"),
        "fakt_regelguete",
        ["versuch_key"],
        unique=False,
        schema="kennwerte",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_fakt_regelguete_versuch_key"), table_name="fakt_regelguete", schema="kennwerte"
    )
    op.drop_table("fakt_regelguete", schema="kennwerte")
    op.drop_index(
        op.f("ix_fakt_kollektiv_versuch_key"), table_name="fakt_kollektiv", schema="kennwerte"
    )
    op.drop_table("fakt_kollektiv", schema="kennwerte")
    op.drop_index(
        op.f("ix_fakt_kennwert_zusatz_versuch_key"),
        table_name="fakt_kennwert_zusatz",
        schema="kennwerte",
    )
    op.drop_table("fakt_kennwert_zusatz", schema="kennwerte")
    op.drop_index(
        op.f("ix_fakt_kennwert_kanal_versuch_key"),
        table_name="fakt_kennwert_kanal",
        schema="kennwerte",
    )
    op.drop_table("fakt_kennwert_kanal", schema="kennwerte")
    op.drop_index(
        op.f("ix_fakt_kennwert_datei_versuch_key"),
        table_name="fakt_kennwert_datei",
        schema="kennwerte",
    )
    op.drop_table("fakt_kennwert_datei", schema="kennwerte")
    op.drop_table("rechenvorschrift", schema="kennwerte")
    op.drop_table("dim_versuch", schema="kennwerte")
    op.drop_table("dim_regelkreis", schema="kennwerte")
    op.drop_table("dim_pruefstand", schema="kennwerte")
    op.drop_table("dim_messdatei", schema="kennwerte")
    op.drop_table("dim_klasse", schema="kennwerte")
    op.drop_table("dim_kennwertart", schema="kennwerte")
    op.drop_table("dim_kanal", schema="kennwerte")
    op.drop_table("dim_datum", schema="kennwerte")
    op.execute("DROP SCHEMA kennwerte")
