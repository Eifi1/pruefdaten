"""Kollektiv nach Schwingbreite und Mittelwert, Arbeit je Messdatei

Das Kollektiv klassierte bisher nur die Schwingbreite. Damit ging die Lage des
Schwingspiels verloren. Jetzt zeigt jede Zeile auf zwei Klassen: Schwingbreite und
Mittelwert. Die Dimension Klasse sagt über die Spalte art, wofür eine Klasse gilt.

Die Arbeit ist eine Zahl je Messdatei aus Kraft und Geschwindigkeit und steht deshalb bei
den Kennwerten der Messdatei.

Die Tabelle des Kollektivs wird neu angelegt. Das geht nur, solange sie leer ist. Mit
Daten bräuchte es zwei Schritte: erst erweitern und umfüllen, später abbauen.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"

SICHT = """
CREATE VIEW kennwerte.sicht_kollektiv AS
SELECT p.name AS pruefstand,
       v.name AS versuch,
       m.lastzyklus,
       k.signal,
       {spalten},
       f.anzahl_schwingspiele,
       f.fassung,
       f.version
FROM (
    SELECT f.*
    FROM (
        SELECT f.*,
               row_number() OVER (
                   PARTITION BY f.messdatei_key, f.kanal_key, {koernung}
                   ORDER BY r.freigegeben_am DESC
               ) AS rang
        FROM kennwerte.fakt_kollektiv f
        JOIN kennwerte.rechenvorschrift r ON r.version = f.version
        JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
        WHERE r.freigegeben_am IS NOT NULL
          AND f.fassung = m.gueltige_fassung
    ) f
    WHERE f.rang = 1
) f
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = f.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = f.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
{klassen}
"""

SICHT_NEU = SICHT.format(
    koernung="f.klasse_breite_key, f.klasse_mittel_key",
    spalten="""b.grenzen_fassung,
       b.nummer AS klasse_schwingbreite,
       b.untergrenze AS schwingbreite_von,
       b.obergrenze AS schwingbreite_bis,
       w.nummer AS klasse_mittelwert,
       w.untergrenze AS mittelwert_von,
       w.obergrenze AS mittelwert_bis,
       b.einheit""",
    klassen="""JOIN kennwerte.dim_klasse b ON b.klasse_key = f.klasse_breite_key
JOIN kennwerte.dim_klasse w ON w.klasse_key = f.klasse_mittel_key""",
)

SICHT_ALT = SICHT.format(
    koernung="f.klasse_key",
    spalten="""c.grenzen_fassung,
       c.nummer AS klasse,
       c.untergrenze,
       c.obergrenze,
       c.einheit""",
    klassen="JOIN kennwerte.dim_klasse c ON c.klasse_key = f.klasse_key",
)


def _nur_wenn_leer() -> None:
    for tabelle in ("fakt_kollektiv", "dim_klasse"):
        zeilen = op.get_bind().execute(sa.text(f"SELECT count(*) FROM kennwerte.{tabelle}"))
        if zeilen.scalar_one() > 0:
            raise RuntimeError(
                f"kennwerte.{tabelle} enthält Daten. Diese Migration legt das Kollektiv neu an "
                "und darf nur auf eine leere Tabelle angewendet werden."
            )


def _fakt_kollektiv(klassen: list[str]) -> None:
    """Legt die Faktentabelle an. klassen sind die Spalten, die auf dim_klasse zeigen."""

    def zeigt_auf(spalte: str, tabelle: str, ziel: str) -> sa.ForeignKeyConstraint:
        return sa.ForeignKeyConstraint(
            [spalte],
            [f"kennwerte.{tabelle}.{ziel}"],
            name=op.f(f"fk_fakt_kollektiv_{spalte}_{tabelle}"),
        )

    op.create_table(
        "fakt_kollektiv",
        sa.Column("messdatei_key", sa.BigInteger(), nullable=False),
        sa.Column("kanal_key", sa.BigInteger(), nullable=False),
        *[sa.Column(spalte, sa.BigInteger(), nullable=False) for spalte in klassen],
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
        zeigt_auf("datum_key", "dim_datum", "datum_key"),
        zeigt_auf("kanal_key", "dim_kanal", "kanal_key"),
        *[zeigt_auf(spalte, "dim_klasse", "klasse_key") for spalte in klassen],
        zeigt_auf("messdatei_key", "dim_messdatei", "messdatei_key"),
        zeigt_auf("pruefstand_key", "dim_pruefstand", "pruefstand_key"),
        zeigt_auf("version", "rechenvorschrift", "version"),
        zeigt_auf("versuch_key", "dim_versuch", "versuch_key"),
        sa.PrimaryKeyConstraint(
            "messdatei_key",
            "kanal_key",
            *klassen,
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


def _kollektiv_abbauen() -> None:
    op.execute("DROP VIEW kennwerte.sicht_kollektiv")
    op.drop_index(op.f("ix_fakt_kollektiv_versuch_key"), "fakt_kollektiv", schema="kennwerte")
    op.drop_table("fakt_kollektiv", schema="kennwerte")


def upgrade() -> None:
    _nur_wenn_leer()
    _kollektiv_abbauen()

    op.add_column("dim_klasse", sa.Column("art", sa.String(20), nullable=False), schema="kennwerte")
    op.create_check_constraint(
        op.f("ck_dim_klasse_art"),
        "dim_klasse",
        "art IN ('schwingbreite', 'mittelwert')",
        schema="kennwerte",
    )
    op.drop_constraint(
        op.f("uq_dim_klasse_messgroesse_grenzen_fassung_nummer"), "dim_klasse", schema="kennwerte"
    )
    op.create_unique_constraint(
        op.f("uq_dim_klasse_messgroesse_art_grenzen_fassung_nummer"),
        "dim_klasse",
        ["messgroesse", "art", "grenzen_fassung", "nummer"],
        schema="kennwerte",
    )

    _fakt_kollektiv(["klasse_breite_key", "klasse_mittel_key"])
    op.execute(SICHT_NEU)

    op.add_column(
        "fakt_kennwert_datei", sa.Column("arbeit_j", sa.Double(), nullable=True), schema="kennwerte"
    )


def downgrade() -> None:
    _nur_wenn_leer()
    op.drop_column("fakt_kennwert_datei", "arbeit_j", schema="kennwerte")
    _kollektiv_abbauen()

    op.drop_constraint(
        op.f("uq_dim_klasse_messgroesse_art_grenzen_fassung_nummer"),
        "dim_klasse",
        schema="kennwerte",
    )
    op.create_unique_constraint(
        op.f("uq_dim_klasse_messgroesse_grenzen_fassung_nummer"),
        "dim_klasse",
        ["messgroesse", "grenzen_fassung", "nummer"],
        schema="kennwerte",
    )
    op.drop_constraint(op.f("ck_dim_klasse_art"), "dim_klasse", schema="kennwerte")
    op.drop_column("dim_klasse", "art", schema="kennwerte")

    _fakt_kollektiv(["klasse_key"])
    op.execute(SICHT_ALT)
