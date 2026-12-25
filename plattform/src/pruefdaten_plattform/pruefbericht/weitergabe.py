"""Wer welche Fassung eines Berichts bekommen hat, und wem eine neuere fehlt.

Ohne das weiss man nach einer neuen Fassung nicht, wer noch mit der alten arbeitet. Einträge
kommen nur dazu. Braucht ein Kunde eine Fassung nicht, etwa weil alle Werte gleich sind, ist
auch das ein Eintrag, mit Begründung.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht, Weitergabe
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von
from pruefdaten_plattform.pruefbericht.ablage import Reihe, reihe_von
from pruefdaten_plattform.pruefbericht.daten import Unpassend
from pruefdaten_plattform.pruefbericht.setzen import ORTSZEIT
from pruefdaten_plattform.verbuchen import Sitzungen

type Art = Literal["weitergegeben", "nicht_noetig"]


class NichtFreigegeben(Exception):
    """Ein Entwurf geht an keinen Kunden."""


@dataclass(frozen=True)
class Ausstehend:
    """Ein Kunde, dem die jüngste freigegebene Fassung fehlt."""

    empfaenger: str
    hat: int | None  # die Fassung, die er zuletzt bekommen hat
    gilt: Pruefbericht


def halte_fest(
    sitzungen: Sitzungen,
    bericht_id: int,
    empfaenger: str,
    wer: Wer,
    *,
    art: Art = "weitergegeben",
    am: date | None = None,
    bemerkung: str | None = None,
    jetzt: datetime | None = None,
) -> None:
    """Vermerkt, dass ein Kunde die Fassung bekommen hat oder nicht braucht.

    LookupError ohne diesen Bericht, NichtFreigegeben bei einem Entwurf, Unpassend bei
    unmöglichen Angaben.
    """
    empfaenger = " ".join(empfaenger.split())
    bemerkung = (bemerkung or "").strip() or None
    heute = (jetzt or datetime.now(ORTSZEIT)).astimezone(ORTSZEIT).date()
    am = am or heute
    if not empfaenger:
        raise Unpassend("Der Kunde fehlt")
    if art == "nicht_noetig" and bemerkung is None:
        raise Unpassend("Warum braucht der Kunde diese Fassung nicht?")
    if am > heute:
        raise Unpassend("Der Tag liegt in der Zukunft")
    with sitzungen.begin() as sitzung:
        bericht = sitzung.get(Pruefbericht, bericht_id)
        if bericht is None:
            raise LookupError(f"Den Prüfbericht {bericht_id} gibt es nicht")
        if bericht.freigegeben_am is None:
            raise NichtFreigegeben(f"Fassung {bericht.nummer} ist noch nicht freigegeben")
        if am < bericht.freigegeben_am.astimezone(ORTSZEIT).date():
            raise Unpassend(f"Fassung {bericht.nummer} war an diesem Tag noch nicht freigegeben")
        # Gross und klein geschrieben ist es derselbe Kunde: Es gilt, wie er zuerst hiess
        for bekannt in kunden(sitzung):
            if bekannt.casefold() == empfaenger.casefold():
                empfaenger = bekannt
        sitzung.add(
            Weitergabe(
                pruefbericht_id=bericht_id,
                empfaenger=empfaenger,
                art=art,
                am=am,
                bemerkung=bemerkung,
                erfasst_von=name_von(wer),
                erfasst_kennung=kennung_von(wer),
            )
        )


def kunden(sitzung: Session) -> list[str]:
    """Alle, die schon einmal etwas bekommen haben."""
    return sorted(set(sitzung.scalars(select(Weitergabe.empfaenger))), key=str.casefold)


def ausstehende(sitzung: Session) -> list[Ausstehend]:
    """Kunden mit einer älteren Fassung, seit der eine mit anderer Grundlage freigegeben ist.

    Unterscheidet sich nur das Aussehen, fehlt dem Kunden nichts.
    """
    je_kunde: dict[tuple[Reihe, str], list[tuple[Weitergabe, Pruefbericht]]] = defaultdict(list)
    for eintrag, bericht in sitzung.execute(
        select(Weitergabe, Pruefbericht)
        .join(Pruefbericht, Pruefbericht.id == Weitergabe.pruefbericht_id)
        .order_by(Pruefbericht.nummer, Weitergabe.id)
    ):
        je_kunde[reihe_von(bericht), eintrag.empfaenger].append((eintrag, bericht))
    if not je_kunde:
        return []
    gueltige: dict[Reihe, Pruefbericht] = {}
    for bericht in sitzung.scalars(
        select(Pruefbericht)
        .where(Pruefbericht.freigegeben_am.is_not(None))
        .order_by(Pruefbericht.nummer)
    ):
        gueltige[reihe_von(bericht)] = bericht
    offen = []
    for (reihe, empfaenger), eintraege in je_kunde.items():
        gilt, zuletzt = gueltige[reihe], eintraege[-1][1]
        if zuletzt.grundlage != gilt.grundlage:
            erhalten = [b.nummer for w, b in eintraege if w.art == "weitergegeben"]
            offen.append(Ausstehend(empfaenger, max(erhalten, default=None), gilt))
    return offen
