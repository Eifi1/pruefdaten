"""FE-Rechnungen mit ihrem Fortschritt

  fe_rechnung    was gerechnet wird, wer es wollte und wie es steht
  fe_iteration   je Iteration die Restkraft, wo sie am grössten ist, und die Korrektur
  fe_inkrement   je beendetem Inkrement die erreichte Modellzeit, auch verworfene Versuche
  fe_zustand     je konvergiertem Inkrement Kraft, Weg und Höchstwerte
  fe_feld        je Schritt Verformung und Spannung auf der Vorderseite, jüngster Stand

Alle melden ihre Änderungen wie in 0008. So sieht die Oberfläche jede Iteration, sobald
sie verbucht ist.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0024"
down_revision = "0023"

TABELLEN = ["fe_rechnung", "fe_iteration", "fe_inkrement", "fe_zustand", "fe_feld"]


def _zeit(name: str, **mehr: object) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), **mehr)  # type: ignore[arg-type]


def _fortschritt(name: str, *spalten: sa.Column[object]) -> None:
    op.create_table(
        name,
        sa.Column("rechnung_id", sa.BigInteger(), nullable=False),
        sa.Column("nummer", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("schritt", sa.Integer(), nullable=False),
        sa.Column("inkrement", sa.Integer(), nullable=False),
        sa.Column("versuch", sa.Integer(), nullable=False),
        *spalten,
        _zeit("zeit", server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["rechnung_id"], ["buch.fe_rechnung.id"], name=f"fk_{name}_rechnung_id_fe_rechnung"
        ),
        sa.PrimaryKeyConstraint("rechnung_id", "nummer", name=f"pk_{name}"),
        schema="buch",
    )


def upgrade() -> None:
    op.create_table(
        "fe_rechnung",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("weg_mm", sa.Float(), nullable=False),
        sa.Column("rueckweg_mm", sa.Float()),
        sa.Column("netz", sa.String(20), nullable=False),
        sa.Column("kleinste_weite", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), server_default="wartet", nullable=False),
        sa.Column("solver", sa.String(100)),
        sa.Column("rechnet_auf", sa.String()),
        sa.Column("fehler", sa.String()),
        _zeit("angelegt_am", server_default=sa.func.now(), nullable=False),
        sa.Column("angelegt_von", sa.String(100), nullable=False),
        sa.Column("angelegt_kennung", sa.String(255)),
        _zeit("begonnen_am"),
        _zeit("gemeldet_am"),
        _zeit("beendet_am"),
        _zeit("abbruch_am"),
        sa.Column("abbruch_von", sa.String(100)),
        sa.Column("abbruch_kennung", sa.String(255)),
        sa.CheckConstraint(
            "status IN ('wartet', 'rechnet', 'fertig', 'gescheitert', 'abgebrochen')",
            name=op.f("ck_fe_rechnung_status"),
        ),
        sa.CheckConstraint("netz IN ('grob', 'mittel', 'fein')", name=op.f("ck_fe_rechnung_netz")),
        sa.PrimaryKeyConstraint("id", name="pk_fe_rechnung"),
        schema="buch",
    )
    op.create_index("ix_fe_rechnung_status", "fe_rechnung", ["status"], schema="buch")
    _fortschritt(
        "fe_iteration",
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.Column("kontaktelemente", sa.Integer(), nullable=False),
        sa.Column("restkraft_prozent", sa.Float()),
        sa.Column("korrektur_prozent", sa.Float()),
        sa.Column("restkraft_knoten", sa.Integer()),
        sa.Column("restkraft_richtung", sa.Integer()),
    )
    _fortschritt(
        "fe_inkrement",
        sa.Column("konvergiert", sa.Boolean(), nullable=False),
        sa.Column("iterationen", sa.Integer(), nullable=False),
        sa.Column("modellzeit", sa.Float(), nullable=False),
        sa.Column("schrittzeit", sa.Float(), nullable=False),
        sa.Column("weite", sa.Float(), nullable=False),
    )
    op.create_table(
        "fe_zustand",
        sa.Column("rechnung_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("nummer", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("kraft_n", sa.Float(), nullable=False),
        sa.Column("weg_mm", sa.Float(), nullable=False),
        sa.Column("spannung_mpa", sa.Float(), nullable=False),
        sa.Column("dehnung_prozent", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["rechnung_id", "nummer"],
            ["buch.fe_inkrement.rechnung_id", "buch.fe_inkrement.nummer"],
            name="fk_fe_zustand_rechnung_id_fe_inkrement",
        ),
        sa.PrimaryKeyConstraint("rechnung_id", "nummer", name="pk_fe_zustand"),
        schema="buch",
    )
    op.create_table(
        "fe_feld",
        sa.Column("rechnung_id", sa.BigInteger(), nullable=False),
        sa.Column("schritt", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("modellzeit", sa.Float(), nullable=False),
        sa.Column("punkte", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["rechnung_id"], ["buch.fe_rechnung.id"], name="fk_fe_feld_rechnung_id_fe_rechnung"
        ),
        sa.PrimaryKeyConstraint("rechnung_id", "schritt", name="pk_fe_feld"),
        schema="buch",
    )
    for tabelle in TABELLEN:
        op.execute(
            f"CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.{tabelle} "
            "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
        )


def downgrade() -> None:
    for tabelle in reversed(TABELLEN):
        op.drop_table(tabelle, schema="buch")
