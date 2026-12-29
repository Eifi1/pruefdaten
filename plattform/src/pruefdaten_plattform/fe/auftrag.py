"""FE-Rechnungen anlegen und abbrechen, und welche warten oder sich nicht mehr melden."""

from datetime import timedelta

from sqlalchemy import func, select, update

from pruefdaten_datenbank.modelle import FeRechnung
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.fe.modell import Eingaben
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von

# Ein laufender Auftrag meldet sich alle paar Sekunden (rechnen.LEBENSZEICHEN_S)
VERSTUMMT_NACH = timedelta(minutes=2)


class SchonBeendet(Exception):
    """Die Rechnung ist schon zu Ende, abzubrechen gibt es nichts."""


def lege_an(sitzungen: Sitzungen, name: str, e: Eingaben, wer: Wer) -> int:
    """Stellt eine Rechnung in die Reihe. Die Steuerung holt sie von dort."""
    with sitzungen.begin() as s:
        neu = FeRechnung(
            name=name,
            weg_mm=e.weg_mm,
            rueckweg_mm=e.rueckweg_mm,
            netz=e.netz,
            kleinste_weite=e.kleinste_weite,
            angelegt_von=name_von(wer),
            angelegt_kennung=kennung_von(wer),
        )
        s.add(neu)
        s.flush()
        return neu.id


def brich_ab(sitzungen: Sitzungen, rechnung_id: int, wer: Wer) -> None:
    """Bricht eine Rechnung ab. Was wartet, endet sofort, was rechnet, bei der nächsten Abfrage.

    LookupError, wenn es sie nicht gibt, SchonBeendet, wenn sie nicht mehr läuft.
    """
    with sitzungen.begin() as s:
        r = s.get(FeRechnung, rechnung_id, with_for_update=True)
        if r is None:
            raise LookupError(f"Die FE-Rechnung {rechnung_id} gibt es nicht")
        if r.status not in ("wartet", "rechnet"):
            raise SchonBeendet(f"Die Rechnung ist schon beendet ({r.status})")
        if r.abbruch_am is None:
            r.abbruch_am = func.now()
            r.abbruch_von = name_von(wer)
            r.abbruch_kennung = kennung_von(wer)
        if r.status == "wartet":
            r.status = "abgebrochen"
            r.beendet_am = func.now()


def wartende(sitzungen: Sitzungen) -> list[int]:
    with sitzungen() as s:
        return list(
            s.scalars(
                select(FeRechnung.id).where(FeRechnung.status == "wartet").order_by(FeRechnung.id)
            )
        )


def beende_verstummte(sitzungen: Sitzungen) -> list[int]:
    """Vermerkt Rechnungen als gescheitert, deren Lauf sich nicht mehr meldet.

    Das geschieht, wenn der Rechner abstürzt: Dann kann der Lauf sein Ende nicht selbst verbuchen.
    """
    with sitzungen.begin() as s:
        return list(
            s.scalars(
                update(FeRechnung)
                .where(
                    FeRechnung.status == "rechnet",
                    FeRechnung.gemeldet_am < func.now() - VERSTUMMT_NACH,
                )
                .values(
                    status="gescheitert",
                    beendet_am=func.now(),
                    fehler="Der Lauf meldet sich nicht mehr, vermutlich ist er abgestürzt",
                )
                .returning(FeRechnung.id)
            )
        )
