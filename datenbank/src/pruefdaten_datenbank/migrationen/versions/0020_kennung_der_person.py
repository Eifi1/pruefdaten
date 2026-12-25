"""Die Kennung der Person neben ihrem Namen

Namen sind nicht eindeutig und ändern sich. Neben jedem steht darum die unveränderliche Kennung
aus dem Anmeldedienst, bei Freigaben auch die Rolle, mit der die Person freigegeben hat.

Leer bleibt beides bei Diensten und bei allen Einträgen von vorher: Damals kannte die
Plattform nur den Namen, und erraten wird hier nichts. Die Spalten sind darum freiwillig und
ein Stand des Codes ohne sie läuft weiter.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"

KENNUNGEN = (
    ("buch", "versuch_aenderung", "wer_kennung"),
    ("buch", "ereignis", "wer_kennung"),
    ("buch", "abgleich", "wer_kennung"),
    ("buch", "regel", "vorgeschlagen_kennung"),
    ("buch", "regel", "freigegeben_kennung"),
    ("buch", "vergleich", "angelegt_kennung"),
    ("buch", "pruefbericht", "erstellt_kennung"),
    ("buch", "pruefbericht", "freigegeben_kennung"),
    ("buch", "weitergabe", "erfasst_kennung"),
    ("kennwerte", "rechenvorschrift", "freigegeben_kennung"),
)
FREIGABEN = (("buch", "regel"), ("buch", "pruefbericht"), ("kennwerte", "rechenvorschrift"))


def upgrade() -> None:
    for schema, tabelle, spalte in KENNUNGEN:
        op.add_column(tabelle, sa.Column(spalte, sa.String(255)), schema=schema)
    for schema, tabelle in FREIGABEN:
        op.add_column(tabelle, sa.Column("freigegeben_rolle", sa.String(30)), schema=schema)


def downgrade() -> None:
    for schema, tabelle in FREIGABEN:
        op.drop_column(tabelle, "freigegeben_rolle", schema=schema)
    for schema, tabelle, spalte in KENNUNGEN:
        op.drop_column(tabelle, spalte, schema=schema)
