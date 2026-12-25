"""Regeln in der Datenbank

Welches Messprogramm eine Datei geschrieben hat und welcher Kanal welches Signal ist, steht
nicht mehr im Code, sondern in «regel», mit Fassungen. Eine neue Fassung wird vorgeschlagen,
an den letzten Dateien angesehen und freigegeben. Je Programm gilt genau eine freigegebene
Grundregel, je Prüfstand höchstens eine freigegebene Ausnahme. Die drei Regeln, die bisher
im Code standen, sind Fassung 1.

Dazu hält jede Untersuchung fest, mit welcher Regel und Ausnahme sie lief, und jede Fassung
einer Datei ihren Aufbau (Dateikopf, Gruppen, Kanäle und ihre Eigenschaften). Aus dem Aufbau
lässt sich eine neue Regel an alten Dateien prüfen, ohne sie zu laden.

Angewendete Migrationen werden nie geändert.
"""

import json
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0016"
down_revision = "0015"

GRUNDSTOCK = json.loads(
    """
{
    "RigControl": {
        "gruppe": "Messung",
        "kanaele": {
            "Zeit_s": "zeit",
            "Kraft_Soll_N": "kraft_soll",
            "Kraft_Ist_N": "kraft_ist",
            "Weg_mm": "weg",
            "Geschw_mm_s": "geschwindigkeit",
            "Temp_C": "temperatur"
        },
        "pflicht": [
            "Kraft_Ist_N",
            "Zeit_s"
        ],
        "stammdaten": {
            "pruefstand": "Pruefstand",
            "auftrag": "Auftrag",
            "projekt": "Projekt",
            "versuch_id": "Versuch",
            "pruefling": "Pruefling",
            "lastzyklus": "Lastzyklus",
            "lastzyklen_geplant": "Lastzyklen_geplant",
            "startzeit": "Startzeit"
        },
        "einheit": "Einheit",
        "ohne": [],
        "feste_einheiten": {}
    },
    "TestSuite": {
        "gruppe": "Data",
        "kanaele": {
            "Force_Cmd": "kraft_soll",
            "Force": "kraft_ist",
            "Displacement": "weg",
            "Velocity": "geschwindigkeit",
            "Temperature": "temperatur"
        },
        "pflicht": [
            "Force"
        ],
        "stammdaten": {
            "pruefstand": "rig",
            "auftrag": "order",
            "projekt": "project",
            "versuch_id": "test_id",
            "pruefling": "specimen",
            "lastzyklus": "block",
            "lastzyklen_geplant": "blocks_planned"
        },
        "einheit": "unit_string",
        "ohne": [],
        "feste_einheiten": {}
    },
    "DuraLab": {
        "gruppe": "raw",
        "kanaele": {
            "t": "zeit",
            "F_set": "kraft_soll",
            "F": "kraft_ist",
            "s": "weg",
            "T": "temperatur",
            "cycle": "schwingspiel"
        },
        "pflicht": [
            "F",
            "t"
        ],
        "stammdaten": {
            "pruefstand": "Station",
            "auftrag": "Job",
            "projekt": "Project",
            "versuch_id": "Run",
            "pruefling": "Part",
            "lastzyklus": "Seq",
            "lastzyklen_geplant": "SeqTotal",
            "startzeit": "Started"
        },
        "einheit": null,
        "ohne": [],
        "feste_einheiten": {}
    }
}
"""
)


def upgrade() -> None:
    op.create_table(
        "regel",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("messprogramm", sa.String(80), nullable=False),
        sa.Column("pruefstand", sa.String(40)),  # leer: die Grundregel des Programms
        sa.Column("fassung", sa.Integer(), nullable=False),
        sa.Column("inhalt", JSONB(), nullable=False),
        sa.Column("stand", sa.String(20), nullable=False),
        sa.Column("vorgeschlagen_von", sa.String(100), nullable=False),
        sa.Column(
            "vorgeschlagen_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("freigegeben_von", sa.String(100)),
        sa.Column("freigegeben_am", sa.DateTime(timezone=True)),
        sa.Column("bemerkung", sa.String()),
        sa.CheckConstraint(
            "stand IN ('vorschlag', 'freigegeben', 'abgeloest', 'verworfen')",
            name=op.f("ck_regel_stand"),
        ),
        sa.CheckConstraint(
            "(stand IN ('freigegeben', 'abgeloest')) = (freigegeben_am IS NOT NULL)",
            name=op.f("ck_regel_freigabe"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_regel")),
        schema="buch",
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_regel_fassung "
        "ON buch.regel (messprogramm, coalesce(pruefstand, ''), fassung)"
    )
    # Je Programm und Prüfstand gilt höchstens eine Fassung
    op.execute(
        "CREATE UNIQUE INDEX ux_regel_gilt "
        "ON buch.regel (messprogramm, coalesce(pruefstand, '')) WHERE stand = 'freigegeben'"
    )
    op.execute(
        "CREATE TRIGGER melde_aenderung AFTER INSERT OR UPDATE OR DELETE ON buch.regel "
        "FOR EACH ROW EXECUTE FUNCTION buch.melde_aenderung()"
    )
    regel = sa.table(
        "regel",
        sa.column("messprogramm", sa.String),
        sa.column("fassung", sa.Integer),
        sa.column("inhalt", JSONB),
        sa.column("stand", sa.String),
        sa.column("vorgeschlagen_von", sa.String),
        sa.column("freigegeben_von", sa.String),
        sa.column("freigegeben_am", sa.DateTime(timezone=True)),
        sa.column("bemerkung", sa.String),
        schema="buch",
    )
    jetzt = datetime.now(UTC)
    op.bulk_insert(
        regel,
        [
            {
                "messprogramm": name,
                "fassung": 1,
                "inhalt": inhalt,
                "stand": "freigegeben",
                "vorgeschlagen_von": "Grundstock",
                "freigegeben_von": "Grundstock",
                "freigegeben_am": jetzt,
                "bemerkung": "Bis Migration 0016 im Code",
            }
            for name, inhalt in GRUNDSTOCK.items()
        ],
    )
    op.add_column("fassung", sa.Column("aufbau", JSONB()), schema="buch")
    for spalte in ("regel_id", "ausnahme_id"):
        op.add_column("untersuchung", sa.Column(spalte, sa.BigInteger()), schema="buch")
        op.create_foreign_key(
            op.f(f"fk_untersuchung_{spalte}_regel"),
            "untersuchung",
            "regel",
            [spalte],
            ["id"],
            source_schema="buch",
            referent_schema="buch",
        )


def downgrade() -> None:
    for spalte in ("ausnahme_id", "regel_id"):
        op.drop_constraint(op.f(f"fk_untersuchung_{spalte}_regel"), "untersuchung", schema="buch")
        op.drop_column("untersuchung", spalte, schema="buch")
    op.drop_column("fassung", "aufbau", schema="buch")
    op.drop_table("regel", schema="buch")
