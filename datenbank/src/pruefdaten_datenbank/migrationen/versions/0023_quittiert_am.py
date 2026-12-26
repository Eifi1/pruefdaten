"""Quittiert am, unlesbare Berichte, feste Werte der Untersuchung, eine Version je Messdatei

Vier Dinge aus der Durchsicht des ganzen Repos:

  fassung.quittiert_am   Seit wann die Quittung im Speicher liegt. Bisher listete die Statusseite
                         dafür bei jedem Aufruf alle Quittungen im Speicher auf. Bei vorhandenen
                         Fassungen ist die Spalte leer, der nächste Abgleich trägt sie nach.
  bericht.fehler         Warum sich ein Bericht des Messrechners nicht lesen liess. Er gilt damit
                         als verbucht und hält den Abgleich nicht mehr auf.
  untersuchung           Ergebnis und Schritt nehmen nur noch die bekannten Werte an.
  sicht_kennwerte,       richten sich nach sicht_gueltig wie seit 0022 das Kollektiv: Alle Werte
  sicht_regelguete       einer Messdatei stammen aus einer Version. Bisher suchten sie die Version
                         für jeden Kennwert einzeln. Hatte die neue Version einen nicht mehr,
                         stand der alte neben den neuen.

Angewendete Migrationen werden nie geändert.
"""

import sqlalchemy as sa
from alembic import context, op

revision = "0023"
down_revision = "0022"

SICHT_KENNWERTE = """
CREATE OR REPLACE VIEW kennwerte.sicht_kennwerte AS
WITH kanal AS (
    SELECT f.*
    FROM kennwerte.fakt_kennwert_kanal f
    JOIN kennwerte.sicht_gueltig g USING (messdatei_key, fassung, version)
),
zusatz AS (
    SELECT f.*
    FROM kennwerte.fakt_kennwert_zusatz f
    JOIN kennwerte.sicht_gueltig g USING (messdatei_key, fassung, version)
),
werte AS (
    SELECT messdatei_key, pruefstand_key, versuch_key, kanal_key, fassung, version,
           'minimum' AS kennwert, minimum AS wert, NULL::varchar AS einheit
    FROM kanal
    UNION ALL
    SELECT messdatei_key, pruefstand_key, versuch_key, kanal_key, fassung, version,
           'maximum', maximum, NULL
    FROM kanal
    UNION ALL
    SELECT messdatei_key, pruefstand_key, versuch_key, kanal_key, fassung, version,
           'mittelwert', mittelwert, NULL
    FROM kanal
    UNION ALL
    SELECT z.messdatei_key, z.pruefstand_key, z.versuch_key, z.kanal_key, z.fassung, z.version,
           a.name, z.wert, a.einheit
    FROM zusatz z
    JOIN kennwerte.dim_kennwertart a ON a.kennwertart_key = z.kennwertart_key
)
SELECT p.name AS pruefstand,
       v.name AS versuch,
       v.auftrag,
       v.projekt,
       v.pruefling,
       m.lastzyklus,
       m.startzeit,
       k.signal,
       k.messgroesse,
       w.kennwert,
       w.wert,
       coalesce(w.einheit, k.einheit) AS einheit,
       w.fassung,
       w.version,
       m.buch_id AS datei_id,
       v.buch_id AS versuch_id
FROM werte w
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = w.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = w.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = w.messdatei_key
JOIN kennwerte.dim_kanal k ON k.kanal_key = w.kanal_key
"""

SICHT_REGELGUETE = """
CREATE OR REPLACE VIEW kennwerte.sicht_regelguete AS
SELECT p.name AS pruefstand,
       v.name AS versuch,
       m.lastzyklus,
       m.startzeit,
       r.name AS regelkreis,
       f.mae,
       f.rmse,
       f.groesste_abweichung,
       f.r2,
       r.einheit,
       f.anzahl_werte,
       f.fassung,
       f.version,
       m.buch_id AS datei_id,
       v.buch_id AS versuch_id
FROM kennwerte.fakt_regelguete f
JOIN kennwerte.sicht_gueltig g USING (messdatei_key, fassung, version)
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = f.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = f.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
JOIN kennwerte.dim_regelkreis r ON r.regelkreis_key = f.regelkreis_key
"""

ERGEBNIS = "ergebnis IN ('geprueft', 'quarantaene', 'abgebrochen', 'ueberholt', 'fehler')"
SCHRITT = "schritt IN ('laden', 'erkennen', 'vereinheitlichen', 'rechnen', 'schreiben')"


def upgrade() -> None:
    op.add_column("fassung", sa.Column("quittiert_am", sa.DateTime(timezone=True)), schema="buch")
    op.add_column("bericht", sa.Column("fehler", sa.String()), schema="buch")
    op.create_check_constraint("ergebnis", "untersuchung", ERGEBNIS, schema="buch")
    op.create_check_constraint("schritt", "untersuchung", SCHRITT, schema="buch")
    op.execute(SICHT_KENNWERTE)
    op.execute(SICHT_REGELGUETE)


def downgrade() -> None:
    vorher = context.script.get_revision("0006").module
    op.execute(vorher.SICHT_REGELGUETE)
    op.execute(vorher.SICHT_KENNWERTE)
    op.drop_constraint("schritt", "untersuchung", schema="buch", type_="check")
    op.drop_constraint("ergebnis", "untersuchung", schema="buch", type_="check")
    op.drop_column("bericht", "fehler", schema="buch")
    op.drop_column("fassung", "quittiert_am", schema="buch")
