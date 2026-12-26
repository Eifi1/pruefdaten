"""Welche Dateien nach einer neuen Version der Rechenvorschrift nachzurechnen sind.

Betroffen ist eine Datei, wenn sich eine Rechnung geändert hat, für die sie die Signale
enthält. Verglichen wird mit der Version, deren Werte das Labor zurzeit sieht. Für alle
anderen Dateien gelten die bisherigen Werte weiter.

Welche Signale eine Datei enthält, sagen ihre sichtbaren Kennwerte und ihr Aufbau, gelesen mit
den Regeln, wie sie jetzt gelten. Die Kennwerte allein genügen nicht: Kennt erst die neue
Version ein Signal, hat die alte zu ihm nichts gerechnet. Eine solche Datei ist immer
betroffen, ihr fehlen mindestens Minimum, Maximum und Mittelwert.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Rechenvorschrift
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.rechnungen import Rechnung, Unterschied, rechnungen, unterschiede
from pruefdaten_fachlogik.verzeichnis import NACH_SIGNAL
from pruefdaten_plattform.regeln import Programm
from pruefdaten_plattform.regelwerk import lade_regelwerk

# Geprüfte Dateien mit der Version, die das Labor sieht, den Signalen darin und den Kanälen der
# gültigen Fassung. Ohne :alle nur die, deren gültige Fassung noch nicht mit der neuen Version
# gerechnet ist. Was in allem gleich ist, steht in einer Zeile: Ein Dauerlauf hat Tausende
# Dateien mit demselben Aufbau, und die Regeln sehen sich jeden nur einmal an.
_SICHTBAR = text("""
WITH einzeln AS (
    SELECT d.id, p.name AS pruefstand, g.version,
           ARRAY(
               SELECT k.signal FROM kennwerte.fakt_kennwert_kanal f
               JOIN kennwerte.dim_kanal k ON k.kanal_key = f.kanal_key
               WHERE f.messdatei_key = g.messdatei_key AND f.fassung = g.fassung
                 AND f.version = g.version
               ORDER BY k.signal
           ) AS signale,
           coalesce(jsonb_path_query_array(a.aufbau, '$.kanaele[*].gruppe'), '[]') AS gruppen,
           coalesce(jsonb_path_query_array(a.aufbau, '$.kanaele[*].kanal'), '[]') AS kanaele
    FROM buch.datei d
    JOIN buch.pruefstand p ON p.id = d.pruefstand_id
    LEFT JOIN LATERAL (
        SELECT aufbau FROM buch.fassung WHERE datei_id = d.id ORDER BY nummer DESC LIMIT 1
    ) a ON true
    LEFT JOIN kennwerte.dim_messdatei m ON m.buch_id = d.id
    LEFT JOIN kennwerte.sicht_gueltig g ON g.messdatei_key = m.messdatei_key
    WHERE d.status = 'geprueft' AND NOT d.deleted
      AND (CAST(:nur AS bigint[]) IS NULL OR d.id = ANY(CAST(:nur AS bigint[])))
      AND (NOT :ohne_gescheiterte OR d.fehler IS NULL)
      AND g.version IS DISTINCT FROM :version
      AND (:alle OR NOT EXISTS (
          SELECT 1 FROM kennwerte.fakt_kennwert_datei n
          WHERE n.messdatei_key = m.messdatei_key
            AND n.fassung = m.gueltige_fassung AND n.version = :version
      ))
)
SELECT pruefstand, version, signale, gruppen, kanaele, array_agg(id) AS dateien
FROM einzeln
GROUP BY pruefstand, version, signale, gruppen, kanaele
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


def _signale_im_aufbau(
    programme: Iterable[Programm], gruppen: list[str], kanaele: list[str]
) -> frozenset[str]:
    """Die Signale, zu denen es Kennwerte gibt, nach den geltenden Regeln."""
    vorhanden = set(zip(gruppen, kanaele, strict=True))
    for p in programme:
        if all((p.gruppe, kanal) in vorhanden for kanal in p.pflicht):
            return frozenset(
                signal
                for kanal, signal in p.kanaele.items()
                if (p.gruppe, kanal) in vorhanden and signal in NACH_SIGNAL
            )
    return frozenset()  # keine Regel passt mehr: Dann zählt, was schon gerechnet ist


def nachzurechnen(
    sitzung: Session,
    version: str = VERSION,
    *,
    auch_gerechnete: bool = False,
    ohne_gescheiterte: bool = False,
    nur: Collection[int] | None = None,
) -> list[int]:
    """Die betroffenen Dateien, die noch keine Kennwerte dieser Version haben.

    Mit `auch_gerechnete` alle betroffenen: Vor der Freigabe kann schon gerechnet sein.
    Mit `ohne_gescheiterte` nur, was nicht auf einen Menschen wartet, weil es schon endgültig
    gescheitert ist. Mit `nur` bloss unter diesen Dateien.
    """
    gleiche = sitzung.execute(
        _SICHTBAR,
        {
            "version": version,
            "alle": auch_gerechnete,
            "ohne_gescheiterte": ohne_gescheiterte,
            "nur": None if nur is None else list(nur),
        },
    ).all()
    if not gleiche:
        return []
    werk = lade_regelwerk(sitzung)
    je_version = {
        alt: unterschiede_zu(sitzung, alt, version)
        for alt in {z.version for z in gleiche}
        if alt is not None
    }
    betroffen: list[int] = []
    for z in gleiche:
        im_aufbau = _signale_im_aufbau(werk.fuer(z.pruefstand), z.gruppen, z.kanaele)
        if _betroffen(je_version.get(z.version), z.signale, im_aufbau):
            betroffen += z.dateien
    return sorted(betroffen)


def _betroffen(
    anders: list[Unterschied] | None, gerechnete: Collection[str], im_aufbau: Collection[str]
) -> bool:
    """Ob sich für eine Datei mit diesen Signalen etwas ändert.

    anders ist None, wenn die Datei noch keine sichtbaren Werte hat oder von einer der beiden
    Versionen nicht festgehalten ist, was sie rechnet.
    """
    if anders is None or not set(im_aufbau) <= set(gerechnete):
        return True
    return any(u.betrifft(gerechnete) for u in anders)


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


def veraltete(
    sitzungen: Sitzungen, version: str = VERSION, *, ohne_gescheiterte: bool = False
) -> list[int]:
    with sitzungen() as sitzung:
        return nachzurechnen(sitzung, version, ohne_gescheiterte=ohne_gescheiterte)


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
    gefragt = {datei for ids in dateien.values() for datei in ids}
    offen = set(nachzurechnen(sitzung, version, nur=gefragt))
    return {versuch for versuch, ids in dateien.items() if not offen.isdisjoint(ids)}
