"""Datumsdimension füllen, Sichten für das Labor

Die Sichten zeigen je Messdatei nur die gültige Fassung und davon die Kennwerte der
zuletzt freigegebenen Version der Rechenvorschrift.

Angewendete Migrationen werden nie geändert. Umbauten laufen in zwei Schritten:
erst erweitern, später abbauen.
"""

from alembic import op

revision = "0003"
down_revision = "0002"

DATUM = """
INSERT INTO kennwerte.dim_datum
    (datum_key, datum, jahr, quartal, monat, kalenderwoche, kw_jahr, wochentag)
SELECT to_char(tag, 'YYYYMMDD')::int,
       tag::date,
       extract(year FROM tag)::int,
       extract(quarter FROM tag)::int,
       extract(month FROM tag)::int,
       extract(week FROM tag)::int,
       extract(isoyear FROM tag)::int,
       extract(isodow FROM tag)::int
FROM generate_series('2020-01-01'::date, '2039-12-31'::date, interval '1 day') AS tag
"""

# Gültig ist je Messdatei die neueste Fassung und davon die zuletzt freigegebene Version.
# {tabelle} ist die Faktentabelle, {koernung} sind ihre Schlüssel ohne Fassung und Version.
GUELTIG = """
SELECT f.*
FROM (
    SELECT f.*,
           row_number() OVER (
               PARTITION BY {koernung} ORDER BY r.freigegeben_am DESC
           ) AS rang
    FROM kennwerte.{tabelle} f
    JOIN kennwerte.rechenvorschrift r ON r.version = f.version
    JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
    WHERE r.freigegeben_am IS NOT NULL
      AND f.fassung = m.gueltige_fassung
) f
WHERE f.rang = 1
"""

SICHT_KENNWERTE = f"""
CREATE VIEW kennwerte.sicht_kennwerte AS
WITH kanal AS ({
    GUELTIG.format(tabelle="fakt_kennwert_kanal", koernung="f.messdatei_key, f.kanal_key")
}),
zusatz AS ({
    GUELTIG.format(
        tabelle="fakt_kennwert_zusatz",
        koernung="f.messdatei_key, f.kanal_key, f.kennwertart_key",
    )
}),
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

SICHT_REGELGUETE = f"""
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
FROM ({GUELTIG.format(tabelle="fakt_regelguete", koernung="f.messdatei_key, f.regelkreis_key")}) f
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = f.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = f.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
JOIN kennwerte.dim_regelkreis r ON r.regelkreis_key = f.regelkreis_key
"""

SICHT_KOLLEKTIV = f"""
CREATE VIEW kennwerte.sicht_kollektiv AS
SELECT p.name AS pruefstand,
       v.name AS versuch,
       m.lastzyklus,
       k.signal,
       c.grenzen_fassung,
       c.nummer AS klasse,
       c.untergrenze,
       c.obergrenze,
       c.einheit,
       f.anzahl_schwingspiele,
       f.fassung,
       f.version
FROM ({
    GUELTIG.format(tabelle="fakt_kollektiv", koernung="f.messdatei_key, f.kanal_key, f.klasse_key")
}) f
JOIN kennwerte.dim_pruefstand p ON p.pruefstand_key = f.pruefstand_key
JOIN kennwerte.dim_versuch v ON v.versuch_key = f.versuch_key
JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
JOIN kennwerte.dim_klasse c ON c.klasse_key = f.klasse_key
"""


def upgrade() -> None:
    op.execute(DATUM)
    op.execute(SICHT_KENNWERTE)
    op.execute(SICHT_REGELGUETE)
    op.execute(SICHT_KOLLEKTIV)


def downgrade() -> None:
    op.execute("DROP VIEW kennwerte.sicht_kollektiv")
    op.execute("DROP VIEW kennwerte.sicht_regelguete")
    op.execute("DROP VIEW kennwerte.sicht_kennwerte")
    op.execute("DELETE FROM kennwerte.dim_datum")
