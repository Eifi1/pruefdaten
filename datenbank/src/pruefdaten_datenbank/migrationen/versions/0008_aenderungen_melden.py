"""Änderungen melden

Die Oberfläche soll sofort sehen, wenn sich die Buchführung ändert, statt alle paar Sekunden
nachzufragen. Darum meldet die Datenbank jede Änderung an den Tabellen, die die Oberfläche
zeigt, mit NOTIFY auf dem Kanal pruefdaten_aenderung. Die Schnittstelle hört darauf und
reicht die Meldung als Server-Sent Event weiter.

Gemeldet wird je Zeile, mit dem Namen der Tabelle. Postgres fasst gleiche Meldungen einer
Transaktion zusammen und stellt sie erst beim Abschluss zu. Eine Transaktion, die zurückgerollt
wird, meldet nichts.

Angewendete Migrationen werden nie geändert.
"""

from alembic import op

revision = "0008"
down_revision = "0007"

TABELLEN = [
    "buch.versuch",
    "buch.datei",
    "buch.fassung",
    "buch.ereignis",
    "buch.abgleich",
    "kennwerte.rechenvorschrift",
    "kennwerte.fakt_kennwert_datei",
]


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION buch.melde_aenderung() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('pruefdaten_aenderung', TG_TABLE_NAME);
            RETURN NULL;
        END
        $$
        """
    )
    for tabelle in TABELLEN:
        op.execute(
            f"CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON {tabelle} "
            "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
        )


def downgrade() -> None:
    for tabelle in TABELLEN:
        op.execute(f"DROP TRIGGER melde_aenderung ON {tabelle}")
    op.execute("DROP FUNCTION buch.melde_aenderung()")
