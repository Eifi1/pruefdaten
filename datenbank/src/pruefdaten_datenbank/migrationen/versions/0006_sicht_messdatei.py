"""Sicht für die Kennwerte je Messdatei, Nummern von Datei und Versuch in allen Sichten

Dauer, Steifigkeit, Arbeit und Zahl der Schwingspiele hatten noch keine Sicht mit der
Regel «gültige Fassung, zuletzt freigegebene Version». Dazu bekommen alle Sichten am Ende
zwei Spalten: die Nummern von Datei und Versuch aus der Buchführung. Damit findet die
Schnittstelle zu einem Kennwert die Datei, aus der er stammt.

Die bestehenden Sichten werden nur um Spalten am Ende erweitert. Abfragen, die sie schon
nutzen, laufen unverändert weiter.

Angewendete Migrationen werden nie geändert.
"""

from alembic import op

revision = "0006"
down_revision = "0005"

SICHT_MESSDATEI = """
CREATE VIEW kennwerte.sicht_messdatei AS
SELECT p.name AS pruefstand,
       v.name AS versuch,
       v.auftrag,
       v.projekt,
       v.pruefling,
       m.lastzyklus,
       m.startzeit,
       f.dauer_s,
       f.abtastrate_hz,
       f.anzahl_schwingspiele,
       f.steifigkeit_n_je_mm,
       f.arbeit_j,
       f.fassung,
       f.version,
       m.buch_id AS datei_id,
       v.buch_id AS versuch_id
FROM (
    SELECT f.*
    FROM (
        SELECT f.*,
               row_number() OVER (
                   PARTITION BY f.messdatei_key ORDER BY r.freigegeben_am DESC
               ) AS rang
        FROM kennwerte.fakt_kennwert_datei f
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
"""

SICHT_KENNWERTE = """
CREATE OR REPLACE VIEW kennwerte.sicht_kennwerte AS
WITH kanal AS (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.kanal_key ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_kennwert_kanal f
    JOIN kennwerte.rechenvorschrift r ON r.version = f.version
    JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
    WHERE r.freigegeben_am IS NOT NULL
      AND f.fassung = m.gueltige_fassung
) f
WHERE f.rang = 1
),
zusatz AS (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.kanal_key, f.kennwertart_key
               ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_kennwert_zusatz f
    JOIN kennwerte.rechenvorschrift r ON r.version = f.version
    JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
    WHERE r.freigegeben_am IS NOT NULL
      AND f.fassung = m.gueltige_fassung
) f
WHERE f.rang = 1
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

SICHT_KENNWERTE_VORHER = """
CREATE VIEW kennwerte.sicht_kennwerte AS
WITH kanal AS (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.kanal_key ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_kennwert_kanal f
    JOIN kennwerte.rechenvorschrift r ON r.version = f.version
    JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
    WHERE r.freigegeben_am IS NOT NULL
      AND f.fassung = m.gueltige_fassung
) f
WHERE f.rang = 1
),
zusatz AS (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.kanal_key, f.kennwertart_key
               ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_kennwert_zusatz f
    JOIN kennwerte.rechenvorschrift r ON r.version = f.version
    JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
    WHERE r.freigegeben_am IS NOT NULL
      AND f.fassung = m.gueltige_fassung
) f
WHERE f.rang = 1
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
       w.version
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
FROM (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.regelkreis_key ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_regelguete f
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
JOIN kennwerte.dim_regelkreis r ON r.regelkreis_key = f.regelkreis_key
"""

SICHT_REGELGUETE_VORHER = """
CREATE VIEW kennwerte.sicht_regelguete AS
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
       f.version
FROM (
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY f.messdatei_key, f.regelkreis_key ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.fakt_regelguete f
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
JOIN kennwerte.dim_regelkreis r ON r.regelkreis_key = f.regelkreis_key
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
FROM (
    SELECT f.*
    FROM (
        SELECT f.*,
               row_number() OVER (
                   PARTITION BY f.messdatei_key, f.kanal_key, f.klasse_von_key, f.klasse_nach_key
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
JOIN kennwerte.dim_klasse a ON a.klasse_key = f.klasse_von_key
JOIN kennwerte.dim_klasse b ON b.klasse_key = f.klasse_nach_key
"""

SICHT_KOLLEKTIV_VORHER = """
CREATE VIEW kennwerte.sicht_kollektiv AS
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
       f.version
FROM (
    SELECT f.*
    FROM (
        SELECT f.*,
               row_number() OVER (
                   PARTITION BY f.messdatei_key, f.kanal_key, f.klasse_von_key, f.klasse_nach_key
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
JOIN kennwerte.dim_klasse a ON a.klasse_key = f.klasse_von_key
JOIN kennwerte.dim_klasse b ON b.klasse_key = f.klasse_nach_key
"""

ERWEITERT = [
    ("sicht_kennwerte", SICHT_KENNWERTE, SICHT_KENNWERTE_VORHER),
    ("sicht_regelguete", SICHT_REGELGUETE, SICHT_REGELGUETE_VORHER),
    ("sicht_kollektiv", SICHT_KOLLEKTIV, SICHT_KOLLEKTIV_VORHER),
]


def upgrade() -> None:
    for _name, neu, _vorher in ERWEITERT:
        op.execute(neu)
    op.execute(SICHT_MESSDATEI)


def downgrade() -> None:
    op.execute("DROP VIEW kennwerte.sicht_messdatei")
    # Spalten lassen sich einer Sicht nicht wegnehmen: abbauen und in alter Form anlegen
    for name, _neu, vorher in ERWEITERT:
        op.execute(f"DROP VIEW kennwerte.{name}")
        op.execute(vorher)
