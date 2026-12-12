"""Kollektiv als Matrix von und nach, Arbeit je Messdatei

Das Kollektiv klassierte bisher nur die Schwingbreite. Damit ging die Lage des
Schwingspiels verloren. Jetzt zeigt jede Zeile auf zwei Klassen: den Wert, von dem das
Schwingspiel ausgeht, und den Wert, zu dem es läuft. Schwingbreite, Mittelwert und
Richtung folgen daraus und stehen in der Sicht.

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
    koernung="f.klasse_von_key, f.klasse_nach_key",
    spalten="""a.grenzen_fassung,
       a.nummer AS klasse_von,
       b.nummer AS klasse_nach,
       (a.untergrenze + a.obergrenze) / 2 AS von,
       (b.untergrenze + b.obergrenze) / 2 AS nach,
       abs((b.untergrenze + b.obergrenze) - (a.untergrenze + a.obergrenze)) / 2 AS schwingbreite,
       (a.untergrenze + a.obergrenze + b.untergrenze + b.obergrenze) / 4 AS mittelwert,
       CASE WHEN b.untergrenze > a.untergrenze THEN 'steigend' ELSE 'fallend' END AS richtung,
       a.einheit""",
    klassen="""JOIN kennwerte.dim_klasse a ON a.klasse_key = f.klasse_von_key
JOIN kennwerte.dim_klasse b ON b.klasse_key = f.klasse_nach_key""",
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
    zeilen = op.get_bind().execute(sa.text("SELECT count(*) FROM kennwerte.fakt_kollektiv"))
    if zeilen.scalar_one() > 0:
        raise RuntimeError(
            "kennwerte.fakt_kollektiv enthält Daten. Diese Migration legt das Kollektiv neu an "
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
    _fakt_kollektiv(["klasse_von_key", "klasse_nach_key"])
    op.execute(SICHT_NEU)

    op.add_column(
        "fakt_kennwert_datei", sa.Column("arbeit_j", sa.Double(), nullable=True), schema="kennwerte"
    )


def downgrade() -> None:
    _nur_wenn_leer()
    op.drop_column("fakt_kennwert_datei", "arbeit_j", schema="kennwerte")
    _kollektiv_abbauen()
    _fakt_kollektiv(["klasse_key"])
    op.execute(SICHT_ALT)
