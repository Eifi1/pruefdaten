"""Was die Datenbank zu jedem Dauerlauf zählt. Alles hier rechnet Postgres.

Ein Dauerlauf hat Tausende Messdateien, und die Statusseite fragt alle paar Sekunden. Darum
kommt je Lauf eine Zeile an und nicht jede Datei, und von der Regelgüte nur, was eine Grenze
verletzt. Was daraus folgt, steht in profillauf.py.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Grenze as EigeneGrenze
from pruefdaten_plattform.grenzen import Grenzwerte

# So viele Überschreitungen kommen mit Einzelheiten an, die jüngsten zuerst
HOECHSTENS = 20


@dataclass(frozen=True)
class Verletzung:
    """Ein Lastzyklus, dessen Regelgüte eine Grenze verletzt."""

    datei_id: int
    lastzyklus: int | None
    regelkreis: str
    r2: float | None
    abweichung_anteil: float | None  # grösste Abweichung durch Soll-Amplitude


@dataclass(frozen=True)
class Laufzahlen:
    versuch_id: int
    versuch: str
    pruefstand: str
    geplant: int | None
    lastzyklen: int  # angekommen
    letzter_lastzyklus: int | None
    erster_start: datetime | None
    letzter_start: datetime | None
    takt_s: float | None  # üblicher Abstand zweier Starts
    # Erst mit ergaenze
    uebliche_groesse: float | None = None  # einer Messdatei, in Byte
    regelkreise: frozenset[str] = frozenset()  # die es an diesem Lauf gibt
    verletzungen: int = 0
    juengste_verletzungen: tuple[Verletzung, ...] = ()


_LAEUFE = text("""
SELECT v.id AS versuch_id, v.name AS versuch, p.name AS pruefstand,
       v.lastzyklen_geplant AS geplant, count(*) AS lastzyklen,
       max(d.lastzyklus) AS letzter_lastzyklus,
       min(d.startzeit) AS erster_start, max(d.startzeit) AS letzter_start,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY d.abstand) AS takt_s
FROM (
    SELECT versuch_id, lastzyklus, startzeit,
           extract(epoch FROM startzeit - lag(startzeit) OVER (
               PARTITION BY versuch_id ORDER BY startzeit
           ))::float AS abstand
    FROM buch.datei
    WHERE NOT deleted AND versuch_id IS NOT NULL
) d
JOIN buch.versuch v ON v.id = d.versuch_id
JOIN buch.pruefstand p ON p.id = v.pruefstand_id
GROUP BY v.id, v.name, p.name, v.lastzyklen_geplant
ORDER BY p.name, v.name
""")

_GROESSEN = text("""
SELECT d.versuch_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY f.groesse_byte) AS groesse
FROM buch.datei d
JOIN buch.fassung f ON f.datei_id = d.id
WHERE d.versuch_id = ANY(:versuche) AND NOT d.deleted AND f.groesse_byte > 0
  AND f.nummer = (SELECT max(nummer) FROM buch.fassung WHERE datei_id = d.id)
GROUP BY d.versuch_id
""")

# Die jüngste Rechnung der gültigen Fassung, auch wenn ihre Version noch nicht freigegeben ist:
# Überwacht wird der Betrieb, nicht ausgewertet
_JUENGSTE_RECHNUNG = """
WITH rechnung AS (
    SELECT DISTINCT ON (f.messdatei_key)
           f.messdatei_key, f.fassung, f.version, d.id AS datei_id, d.versuch_id, d.lastzyklus
    FROM buch.datei d
    JOIN kennwerte.dim_messdatei m ON m.buch_id = d.id
    JOIN kennwerte.fakt_kennwert_datei f
      ON f.messdatei_key = m.messdatei_key AND f.fassung = m.gueltige_fassung
    WHERE d.versuch_id = ANY(:versuche) AND NOT d.deleted
    ORDER BY f.messdatei_key, f.berechnet_am DESC
)
"""

_KREISE = text(f"""
{_JUENGSTE_RECHNUNG}
SELECT DISTINCT r.versuch_id, k.name AS regelkreis
FROM rechnung r
JOIN kennwerte.fakt_regelguete g USING (messdatei_key, fassung, version)
JOIN kennwerte.dim_regelkreis k USING (regelkreis_key)
""")

# Dieselbe Bedingung wie grenzen.verletzt, ein Test vergleicht beide
_VERLETZUNGEN = text(f"""
{_JUENGSTE_RECHNUNG},
grenze AS (
    SELECT * FROM unnest(
        CAST(:g_versuch AS bigint[]), CAST(:g_kreis AS text[]),
        CAST(:g_r2 AS float[]), CAST(:g_abweichung AS float[])
    ) AS g (versuch_id, regelkreis, r2_mindestens, abweichung_hoechstens)
),
guete AS (
    SELECT r.versuch_id, r.datei_id, r.lastzyklus, k.name AS regelkreis, g.r2,
           g.groesste_abweichung / nullif((s.maximum - s.minimum) / 2, 0) AS anteil
    FROM rechnung r
    JOIN kennwerte.fakt_regelguete g USING (messdatei_key, fassung, version)
    JOIN kennwerte.dim_regelkreis k USING (regelkreis_key)
    JOIN kennwerte.dim_kanal c ON c.signal = k.soll_signal
    LEFT JOIN kennwerte.fakt_kennwert_kanal s
           ON s.messdatei_key = r.messdatei_key AND s.fassung = r.fassung
          AND s.version = r.version AND s.kanal_key = c.kanal_key
),
verletzt AS (
    SELECT q.*,
           count(*) OVER (PARTITION BY q.versuch_id) AS anzahl,
           row_number() OVER (
               PARTITION BY q.versuch_id
               ORDER BY coalesce(q.lastzyklus, 0) DESC, q.datei_id, q.regelkreis
           ) AS rang
    FROM guete q
    JOIN grenze g USING (versuch_id, regelkreis)
    WHERE q.r2 < g.r2_mindestens OR q.anteil > g.abweichung_hoechstens
)
SELECT * FROM verletzt WHERE rang <= {HOECHSTENS} ORDER BY versuch_id, rang
""")


def laufzahlen(sitzung: Session) -> list[Laufzahlen]:
    """Je Versuch mit Messdateien, was sich ohne Kennwerte sagen lässt."""
    return [Laufzahlen(**z._mapping) for z in sitzung.execute(_LAEUFE)]


def eigene_grenzen(sitzung: Session) -> dict[int, dict[str, EigeneGrenze]]:
    """Je Versuch die Grenzen, die für ihn gesetzt sind."""
    eigene: dict[int, dict[str, EigeneGrenze]] = defaultdict(dict)
    for g in sitzung.scalars(select(EigeneGrenze)):
        eigene[g.versuch_id][g.regelkreis] = g
    return eigene


def ergaenze(
    sitzung: Session,
    laeufe: Collection[Laufzahlen],
    grenzen: Mapping[int, Mapping[str, Grenzwerte]],
) -> list[Laufzahlen]:
    """Dieselben Läufe mit Grösse, Regelkreisen und Überschreitungen.

    grenzen nennt je Versuch, was für ihn gilt.
    """
    ids = [lauf.versuch_id for lauf in laeufe]
    if not ids:
        return []
    groessen = {z.versuch_id: z.groesse for z in sitzung.execute(_GROESSEN, {"versuche": ids})}
    kreise: dict[int, set[str]] = defaultdict(set)
    for z in sitzung.execute(_KREISE, {"versuche": ids}):
        kreise[z.versuch_id].add(z.regelkreis)
    flach = [(v, kreis, g) for v in ids for kreis, g in grenzen[v].items()]
    anzahl: dict[int, int] = {}
    verletzt: dict[int, list[Verletzung]] = defaultdict(list)
    for z in sitzung.execute(
        _VERLETZUNGEN,
        {
            "versuche": ids,
            "g_versuch": [v for v, _, _ in flach],
            "g_kreis": [kreis for _, kreis, _ in flach],
            "g_r2": [g.r2_mindestens for _, _, g in flach],
            "g_abweichung": [g.abweichung_hoechstens for _, _, g in flach],
        },
    ):
        anzahl[z.versuch_id] = z.anzahl
        verletzt[z.versuch_id].append(
            Verletzung(z.datei_id, z.lastzyklus, z.regelkreis, z.r2, z.anteil)
        )
    return [
        replace(
            lauf,
            uebliche_groesse=groessen.get(lauf.versuch_id),
            regelkreise=frozenset(kreise[lauf.versuch_id]),
            verletzungen=anzahl.get(lauf.versuch_id, 0),
            juengste_verletzungen=tuple(verletzt[lauf.versuch_id]),
        )
        for lauf in laeufe
    ]
