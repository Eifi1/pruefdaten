"""Welche fertigen Dauerläufe einen neuen Prüfbericht brauchen.

Die Steuerung fragt jede Minute. Die genaue Prüfung liest jede Messdatei eines Laufs, darum
sucht zuerst die Datenbank heraus, wo sich etwas geändert haben kann.
"""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.pruefbericht.grundlage import grundlagen

# Ein Bericht trägt die Zeit, zu der sein Lauf begann, und die Uhren der Rechner gehen nicht
# gleich. Was so kurz davor geschah, wird darum noch einmal genau geprüft
SPIELRAUM = timedelta(hours=1)

# Alle geplanten Lastzyklen sind da, nichts wartet, und seit dem jüngsten Bericht geschah etwas:
# an einer Datei, an ihren Kennwerten, an Stammdaten oder Grenzen, oder eine Version der
# Rechenvorschrift kam dazu oder wurde freigegeben. Mit ihr ändern sich auch die üblichen Grenzen
_KANDIDATEN = text("""
SELECT v.id
FROM buch.versuch v
JOIN LATERAL (
    SELECT count(DISTINCT lastzyklus) AS lastzyklen, bool_or(status = 'eingegangen') AS wartet
    FROM buch.datei WHERE versuch_id = v.id
) d ON true
LEFT JOIN LATERAL (
    SELECT erstellt_am FROM buch.pruefbericht
    WHERE versuch_id = v.id ORDER BY nummer DESC LIMIT 1
) b ON true
WHERE d.lastzyklen >= v.lastzyklen_geplant AND NOT d.wartet
  AND (b.erstellt_am IS NULL OR b.erstellt_am - CAST(:spielraum AS interval) < greatest(
      (SELECT max(e.zeit) FROM buch.ereignis e
       JOIN buch.datei x ON x.id = e.datei_id WHERE x.versuch_id = v.id),
      (SELECT max(f.berechnet_am) FROM kennwerte.fakt_kennwert_datei f
       JOIN kennwerte.dim_messdatei m ON m.messdatei_key = f.messdatei_key
       JOIN buch.datei x ON x.id = m.buch_id WHERE x.versuch_id = v.id),
      (SELECT max(a.zeit) FROM buch.versuch_aenderung a WHERE a.versuch_id = v.id),
      (SELECT max(greatest(r.quelltext_am, r.freigegeben_am)) FROM kennwerte.rechenvorschrift r)
  ))
""")


@dataclass(frozen=True)
class Faellig:
    versuch_id: int
    nummer: int  # die Fassung, die entstehen soll
    grundlage: str


def kandidaten(sitzung: Session) -> list[int]:
    """Wo ein neuer Bericht nötig sein kann. Ob er es ist, sagt erst die Grundlage.

    Stellt nur der Prüfstand sein Messprogramm um, zählt das hier nicht: Ein fertiger Lauf
    bekommt dadurch keinen neuen Bericht von selbst, erstellen lässt er sich weiterhin.
    """
    return list(sitzung.scalars(_KANDIDATEN, {"spielraum": SPIELRAUM}))


def faellige(sitzungen: Sitzungen) -> list[Faellig]:
    """Fertige Dauerläufe, deren jüngster Prüfbericht nicht den heutigen Stand zeigt.

    Eine neue Vorlage allein macht keinen Bericht fällig: Sonst entstünde nach jeder
    Änderung am Aussehen zu jedem alten Lauf eine neue Fassung. Vergleiche entstehen nur
    von Hand.
    """
    with sitzungen() as sitzung:
        ids = kandidaten(sitzung)
        if not ids:
            return []
        juengste = {
            b.versuch_id: b
            for b in sitzung.scalars(
                select(Pruefbericht)
                .where(Pruefbericht.versuch_id.in_(ids))
                .order_by(Pruefbericht.nummer)
            )
        }
        offen = []
        for versuch_id, grundlage in sorted(grundlagen(sitzung, ids).items()):
            if not grundlage.fertig:
                continue
            bisher = juengste.get(versuch_id)
            summe = grundlage.pruefsumme
            if bisher is None or bisher.grundlage != summe:
                offen.append(Faellig(versuch_id, bisher.nummer + 1 if bisher else 1, summe))
        return offen
