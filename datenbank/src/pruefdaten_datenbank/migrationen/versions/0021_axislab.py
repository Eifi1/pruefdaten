"""Regel für ein Messprogramm mit mehreren Regelkreisen

AxisLab regelt Weg, Drehmoment, Druck, Temperatur und Feuchte. Seine Regel kommt wie die
ersten drei als Fassung 1 in die Datenbank. Gibt es dort schon eine Regel mit diesem Namen,
bleibt sie, wie sie ist.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"

REGEL = """
{
    "gruppe": "Bench",
    "kanaele": {
        "Time": "zeit",
        "Stroke.Set": "weg_soll",
        "Stroke.Act": "weg",
        "Force.Act": "kraft_ist",
        "Torque.Set": "drehmoment_soll",
        "Torque.Act": "drehmoment_ist",
        "Press.Set": "druck_soll",
        "Press.Act": "druck_ist",
        "Temp.Set": "temperatur_soll",
        "Temp.Act": "temperatur",
        "Humid.Set": "feuchte_soll",
        "Humid.Act": "feuchte_ist"
    },
    "pflicht": [
        "Stroke.Act",
        "Time",
        "Torque.Act"
    ],
    "stammdaten": {
        "pruefstand": "Bench",
        "auftrag": "Order",
        "projekt": "Project",
        "versuch_id": "Test",
        "pruefling": "Specimen",
        "lastzyklus": "Cycle",
        "lastzyklen_geplant": "CyclesPlanned",
        "startzeit": "Start"
    },
    "einheit": "Unit",
    "ohne": [],
    "feste_einheiten": {}
}
"""


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO buch.regel (messprogramm, fassung, inhalt, stand, vorgeschlagen_von, "
            "freigegeben_von, freigegeben_am, bemerkung) "
            "SELECT 'AxisLab', 1, CAST(:inhalt AS jsonb), 'freigegeben', 'Grundstock', "
            "'Grundstock', now(), 'Mit Migration 0021' "
            "WHERE NOT EXISTS (SELECT 1 FROM buch.regel WHERE messprogramm = 'AxisLab')"
        ).bindparams(inhalt=REGEL)
    )


def downgrade() -> None:
    eigene = (
        "SELECT id FROM buch.regel WHERE messprogramm = 'AxisLab' "
        "AND fassung = 1 AND vorgeschlagen_von = 'Grundstock'"
    )
    op.execute(f"UPDATE buch.untersuchung SET regel_id = NULL WHERE regel_id IN ({eigene})")
    op.execute(f"DELETE FROM buch.regel WHERE id IN ({eigene})")
