"""Welche Dateien nach einer neuen Version der Rechenvorschrift nachzurechnen sind.

Betroffen ist eine Datei, wenn sich eine Rechnung geändert hat, für die sie die Signale
enthält. Verglichen wird mit der Version, deren Werte das Labor zurzeit sieht. Für alle
anderen Dateien gelten die bisherigen Werte weiter.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Rechenvorschrift
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.rechnungen import Rechnung, Unterschied, rechnungen, unterschiede
from pruefdaten_plattform.verbuchen import Sitzungen

# Geprüfte Dateien mit der Version, die das Labor sieht, und den Signalen darin. Ohne :alle nur
# die, deren gültige Fassung noch nicht mit der neuen Version gerechnet ist
_SICHTBAR = text("""
SELECT d.id, g.version, array_remove(array_agg(k.signal), NULL) AS signale
FROM buch.datei d
LEFT JOIN kennwerte.dim_messdatei m ON m.buch_id = d.id
LEFT JOIN kennwerte.sicht_gueltig g ON g.messdatei_key = m.messdatei_key
LEFT JOIN kennwerte.fakt_kennwert_kanal f
       ON f.messdatei_key = g.messdatei_key AND f.fassung = g.fassung AND f.version = g.version
LEFT JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
WHERE d.status = 'geprueft' AND NOT d.deleted
  AND (:alle OR NOT EXISTS (
      SELECT 1 FROM kennwerte.fakt_kennwert_datei n
      WHERE n.messdatei_key = m.messdatei_key
        AND n.fassung = m.gueltige_fassung AND n.version = :version
  ))
GROUP BY d.id, g.version
ORDER BY d.id
""")

# Welche Signale die gültige Fassung enthält, gleich mit welcher Version sie gerechnet ist
_SIGNALE = text("""
SELECT d.id, d.versuch_id, v.name AS versuch, array_agg(DISTINCT k.signal) AS signale
FROM buch.datei d
JOIN buch.versuch v ON v.id = d.versuch_id
JOIN kennwerte.dim_messdatei m ON m.buch_id = d.id
JOIN kennwerte.fakt_kennwert_kanal f
  ON f.messdatei_key = m.messdatei_key AND f.fassung = m.gueltige_fassung
JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
WHERE d.status = 'geprueft' AND NOT d.deleted
GROUP BY d.id, d.versuch_id, v.name
ORDER BY d.id
""")


@dataclass
class Auswirkung:
    """Was nachzurechnen wäre, wenn sich diese Rechnung änderte."""

    rechnung: Rechnung
    dateien: list[int] = field(default_factory=list)
    versuche: dict[int, str] = field(default_factory=dict)  # Nummer -> Name


def _bekannte(sitzung: Session) -> dict[str, list[Rechnung] | None]:
    """Je Version ihre Rechnungen, soweit festgehalten."""
    bekannt: dict[str, list[Rechnung] | None] = {
        v.version: None
        if v.rechnungen is None
        else [Rechnung(**{**r, "braucht": tuple(r["braucht"])}) for r in v.rechnungen]
        for v in sitzung.scalars(select(Rechenvorschrift))
    }
    return bekannt | {VERSION: rechnungen()}


def unterschiede_zu(sitzung: Session, alt: str, neu: str) -> list[Unterschied] | None:
    """Was die neue Version anders rechnet. None, wenn es von einer nicht bekannt ist."""
    bekannt = _bekannte(sitzung)
    vorher, nachher = bekannt.get(alt), bekannt.get(neu)
    if alt == neu:
        return []
    return None if vorher is None or nachher is None else unterschiede(vorher, nachher)


def nachzurechnen(
    sitzung: Session, version: str = VERSION, *, auch_gerechnete: bool = False
) -> list[int]:
    """Die betroffenen Dateien, die noch keine Kennwerte dieser Version haben.

    Mit `auch_gerechnete` alle betroffenen: Vor der Freigabe kann schon gerechnet sein.
    """
    je_version: dict[str, list[Unterschied] | None] = {}
    betroffen = []
    for z in sitzung.execute(_SICHTBAR, {"version": version, "alle": auch_gerechnete}):
        if z.version is not None:
            if z.version not in je_version:
                je_version[z.version] = unterschiede_zu(sitzung, z.version, version)
            anders = je_version[z.version]
            if anders is not None and not any(u.betrifft(z.signale) for u in anders):
                continue
        betroffen.append(z.id)
    return betroffen


def auswirkungen(sitzung: Session) -> list[Auswirkung]:
    """Je Rechnung, welche Dateien und Dauerläufe ihre Änderung beträfe. Schreibt nichts."""
    ergebnis = [Auswirkung(r) for r in rechnungen()]
    for z in sitzung.execute(_SIGNALE):
        for a in ergebnis:
            if Unterschied(a.rechnung.bezeichnung, "geaendert", a.rechnung.braucht).betrifft(
                z.signale
            ):
                a.dateien.append(z.id)
                a.versuche[z.versuch_id] = z.versuch
    return ergebnis


def veraltete(sitzungen: Sitzungen, version: str = VERSION) -> list[int]:
    with sitzungen() as sitzung:
        return nachzurechnen(sitzung, version)


def freigegebene(sitzung: Session) -> str | None:
    """Die zuletzt freigegebene Version."""
    return sitzung.scalars(
        select(Rechenvorschrift.version)
        .where(Rechenvorschrift.freigegeben_am.is_not(None))
        .order_by(Rechenvorschrift.freigegeben_am.desc())
        .limit(1)
    ).first()


def mit_ausstehenden(sitzung: Session, dateien: Mapping[int, Iterable[int]]) -> set[int]:
    """Die Versuche, von denen eine Datei noch auf die freigegebene Version wartet."""
    version = freigegebene(sitzung)
    if version is None:
        return set()
    offen = set(nachzurechnen(sitzung, version))
    return {versuch for versuch, ids in dateien.items() if not offen.isdisjoint(ids)}
