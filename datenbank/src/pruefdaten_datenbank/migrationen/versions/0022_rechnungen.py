"""Rechnungen je Version, und das Kollektiv ganz aus einer Version

Jede Version hält fest, was sie rechnet: je Rechnung eine Kennung und die Signale, die sie
braucht. Nach einer Freigabe rechnet die Plattform nur die Dateien nach, bei denen sich eine
Kennung unterscheidet. Für die Versionen 1.0.0 und 1.1.0 trägt diese Migration das nach.

Die Sicht sicht_gueltig nennt je Messdatei die Fassung und Version, die gilt. Das Kollektiv
richtet sich danach. Bisher suchte es die Version für jede Zelle einzeln: Hatte die neue
Version eine Zelle nicht mehr, blieb die der alten stehen, und die Summe war zu gross.

Angewendete Migrationen werden nie geändert.
"""

import json

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0022"
down_revision = "0021"

KRAFT = ["kraft_soll", "kraft_ist"]
IMMER = [
    ("grundkennwerte", "Minimum, Maximum, Mittelwert", "grundkennwerte 1", []),
    ("leistung", "Leistung und Arbeit", "leistung 1", ["kraft_ist", "geschwindigkeit"]),
    ("hauptfrequenz", "Hauptfrequenz", "spektrum 1", ["kraft_ist"]),
    ("steifigkeit", "Steifigkeit", "steifigkeit 1", ["kraft_ist", "weg"]),
    ("regelguete/kraft", "Regelgüte Kraft", "regelguete 1, N", KRAFT),
    ("kollektiv/kraft_soll", "Kollektiv Kraft Soll", "rainflow 1, Klassen 1", ["kraft_soll"]),
    ("kollektiv/kraft_ist", "Kollektiv Kraft Ist", "rainflow 1, Klassen 1", ["kraft_ist"]),
]
SEIT_1_1 = [
    *(
        (f"regelguete/{kreis}", f"Regelgüte {name}", f"regelguete 1, {einheit}", signale)
        for kreis, name, einheit, signale in [
            ("weg", "Weg", "mm", ["weg_soll", "weg"]),
            ("drehmoment", "Drehmoment", "Nm", ["drehmoment_soll", "drehmoment_ist"]),
            ("druck", "Druck", "bar", ["druck_soll", "druck_ist"]),
            ("temperatur", "Temperatur", "°C", ["temperatur_soll", "temperatur"]),
            ("feuchte", "Feuchte", "%", ["feuchte_soll", "feuchte_ist"]),
        ]
    ),
    *(
        (f"kollektiv/{signal}", f"Kollektiv {name}", "rainflow 1, Klassen 1", [signal])
        for signal, name in [
            ("drehmoment_soll", "Drehmoment Soll"),
            ("drehmoment_ist", "Drehmoment Ist"),
            ("druck_soll", "Druck Soll"),
            ("druck_ist", "Druck Ist"),
        ]
    ),
]

SICHT_GUELTIG = """
CREATE VIEW kennwerte.sicht_gueltig AS
SELECT DISTINCT ON (f.messdatei_key) f.messdatei_key, f.fassung, f.version
FROM kennwerte.fakt_kennwert_datei f
JOIN kennwerte.rechenvorschrift r ON r.version = f.version
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
WHERE r.freigegeben_am IS NOT NULL
  AND f.fassung = m.gueltige_fassung
ORDER BY f.messdatei_key, r.freigegeben_am DESC
"""

SICHT_KOLLEKTIV = """
CREATE OR REPLACE VIEW kennwerte.sicht_kollektiv AS
SELECT p.name AS pruefstand,
       v.name AS versuch,
       m.lastzyklus,
       k.signal,
       a.grenzen_fassung,
       a.nummer AS klasse_von,
       b.nummer AS klasse_nach,
       (a.untergrenze + a.obergrenze) / 2 AS von,
       (b.untergrenze + b.obergrenze) / 2 AS nach,
       abs((b.untergrenze + b.obergrenze) - (a.untergrenze + a.obergrenze)) / 2 AS schwingbreite,
       (a.untergrenze + a.obergrenze + b.untergrenze + b.obergrenze) / 4 AS mittelwert,
       CASE WHEN b.untergrenze > a.untergrenze THEN 'steigend' ELSE 'fallend' END AS richtung,
       a.einheit,
       f.anzahl_schwingspiele,
       f.fassung,
       f.version,
       m.buch_id AS datei_id,
       v.buch_id AS versuch_id
FROM kennwerte.fakt_kollektiv f
JOIN kennwerte.sicht_gueltig g USING (messdatei_key, fassung, version)
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = f.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = f.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
JOIN kennwerte.dim_klasse a ON a.klasse_key = f.klasse_von_key
JOIN kennwerte.dim_klasse b ON b.klasse_key = f.klasse_nach_key
"""


def upgrade() -> None:
    op.add_column("rechenvorschrift", sa.Column("rechnungen", JSONB()), schema="kennwerte")
    for version, liste in (("1.0.0", IMMER), ("1.1.0", IMMER + SEIT_1_1)):
        inhalt = [{"name": n, "bezeichnung": b, "kennung": k, "braucht": s} for n, b, k, s in liste]
        op.execute(
            sa.text(
                "UPDATE kennwerte.rechenvorschrift SET rechnungen = CAST(:inhalt AS jsonb) "
                "WHERE version = :version"
            ).bindparams(inhalt=json.dumps(inhalt, ensure_ascii=False), version=version)
        )
    op.execute(SICHT_GUELTIG)
    op.execute(SICHT_KOLLEKTIV)


def downgrade() -> None:
    vorher = context.script.get_revision("0006").module
    op.execute(vorher.SICHT_KOLLEKTIV)
    op.execute("DROP VIEW kennwerte.sicht_gueltig")
    op.drop_column("rechenvorschrift", "rechnungen", schema="kennwerte")
