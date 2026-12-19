"""Rückweg zum Messrechner

Der Übergabedienst berichtet, wann er eine Quittung abgeholt und wann er eine Datei lokal
gelöscht hat. Die Fassung trägt beides, beim Löschen auch den Grund: nach der Frist oder
früher, weil der Platz knapp wurde. Ist eine gelöschte Datei wieder aufgetaucht, ist die
Zeit des Löschens wieder leer.

Jeder Bericht wird einmal verbucht. Die Tabelle «bericht» hält fest, welche es schon sind,
damit der Abgleich verpasste nachholen kann.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.add_column("fassung", sa.Column("abgeholt_am", sa.DateTime(timezone=True)), schema="buch")
    op.add_column(
        "fassung", sa.Column("lokal_geloescht_am", sa.DateTime(timezone=True)), schema="buch"
    )
    op.add_column("fassung", sa.Column("lokal_geloescht_grund", sa.String(20)), schema="buch")
    op.create_table(
        "bericht",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("schluessel", sa.String(400), nullable=False),
        sa.Column("pruefstand", sa.String(50), nullable=False),
        sa.Column("zeit", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "verbucht_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ereignisse", sa.Integer(), nullable=False),
        sa.Column("unbekannt", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bericht")),
        sa.UniqueConstraint("schluessel", name=op.f("uq_bericht_schluessel")),
        schema="buch",
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.bericht "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )


def downgrade() -> None:
    op.drop_table("bericht", schema="buch")
    op.drop_column("fassung", "lokal_geloescht_grund", schema="buch")
    op.drop_column("fassung", "lokal_geloescht_am", schema="buch")
    op.drop_column("fassung", "abgeholt_am", schema="buch")
