"""Prüfberichte und abgelegte Vergleiche mit ihren Fassungen."""

from collections.abc import Sequence
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht, Vergleich, Versuch, Weitergabe
from pruefdaten_plattform.pruefbericht.ablage import (
    Reihe,
    laeufe_des_vergleichs,
    lage_des_vergleichs,
    reihe_von,
)
from pruefdaten_plattform.pruefbericht.daten import bereiche
from pruefdaten_plattform.pruefbericht.grundlage import grundlagen
from pruefdaten_plattform.pruefbericht.laufvergleich import VORLAGE as VORLAGE_VERGLEICH
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_plattform.pruefbericht.laufvergleich import stand_des_pruefberichts
from pruefdaten_plattform.pruefbericht.setzen import VORLAGE
from pruefdaten_plattform.pruefbericht.weitergabe import ausstehende
from pruefdaten_schnittstelle import modelle as m

Berichtsstand = Literal["entwurf", "freigegeben", "ueberholt"]


def _stand(b: Pruefbericht, juengste: Pruefbericht, heute: str) -> Berichtsstand:
    if b.freigegeben_am is not None:
        return "freigegeben"
    return "entwurf" if b is juengste and b.grundlage == heute else "ueberholt"


def fassungen_der_reihe(sitzung: Session, reihe: Reihe) -> Sequence[Pruefbericht]:
    return sitzung.scalars(
        select(Pruefbericht).where(reihe.gehoert_dazu).order_by(Pruefbericht.nummer.desc())
    ).all()


def pruefberichte(sitzung: Session, reihe: Reihe) -> m.Pruefberichte | None:
    """Alle Fassungen einer Reihe, und ob eine neue etwas brächte."""
    if reihe.art == "versuch":
        grundlage = grundlagen(sitzung, [reihe.id]).get(reihe.id)
        if grundlage is None:
            return None
        heute, fertig, vorlage = grundlage.pruefsumme, grundlage.fertig, VORLAGE
        fehlend = bereiche(grundlage.fehlend)
        hindernis = None if grundlage.nummern else "Es gibt noch keine freigegebenen Kennwerte"
    else:
        laeufe = laeufe_des_vergleichs(sitzung, reihe.id)
        if not laeufe:
            return None
        lage = lage_des_vergleichs(sitzung, laeufe)
        heute, fertig, vorlage = lage.grundlage, lage.fertig, VORLAGE_VERGLEICH
        fehlend, hindernis = "", lage.hindernis
    eintraege = fassungen_der_reihe(sitzung, reihe)
    weitergaben: dict[int, list[m.WeitergabeAus]] = {b.id: [] for b in eintraege}
    for w in sitzung.scalars(
        select(Weitergabe)
        .where(Weitergabe.pruefbericht_id.in_(weitergaben))
        .order_by(Weitergabe.am, Weitergabe.id)
    ):
        weitergaben[w.pruefbericht_id].append(
            m.WeitergabeAus.model_validate(w, from_attributes=True)
        )
    juengste = eintraege[0] if eintraege else None
    return m.Pruefberichte(
        berichte=[
            m.PruefberichtAus(
                id=b.id,
                nummer=b.nummer,
                stand=_stand(b, eintraege[0], heute),
                aktuell=b.grundlage == heute,
                vorlage=b.vorlage,
                erstellt_am=b.erstellt_am,
                erstellt_von=b.erstellt_von,
                freigegeben_am=b.freigegeben_am,
                freigegeben_von=b.freigegeben_von,
                freigegeben_kennung=b.freigegeben_kennung,
                freigegeben_rolle=b.freigegeben_rolle,
                bemerkung=b.bemerkung,
                sha256=b.sha256,
                weitergaben=weitergaben[b.id],
            )
            for b in eintraege
        ],
        hindernis=hindernis,
        neu_sinnvoll=juengste is None or (juengste.grundlage, juengste.vorlage) != (heute, vorlage),
        fertig=fertig,
        fehlend=fehlend,
        ausstehend=[
            m.AusstehendAus(empfaenger=a.empfaenger, hat=a.hat, gilt=a.gilt.nummer)
            for a in ausstehende(sitzung)
            if reihe_von(a.gilt) == reihe
        ],
    )


def pruefbericht(sitzung: Session, bericht_id: int) -> tuple[Pruefbericht, str] | None:
    """Der Eintrag und wie sein PDF heisst, ohne Fassung und Endung."""
    bericht = sitzung.get(Pruefbericht, bericht_id)
    if bericht is None:
        return None
    if bericht.versuch_id is not None:
        return bericht, f"pruefbericht-{sitzung.get_one(Versuch, bericht.versuch_id).name}"
    nummer = sitzung.get_one(Vergleich, bericht.vergleich_id).nummer
    return bericht, f"vergleichsbericht-{kennung_des_vergleichs(nummer)}"


def _laeufe(sitzung: Session, versuch_ids: Sequence[int]) -> list[m.VergleichslaufAus]:
    laeufe = []
    for versuch_id in versuch_ids:
        g = grundlagen(sitzung, [versuch_id])[versuch_id]
        stand = stand_des_pruefberichts(sitzung, versuch_id, g.pruefsumme)
        laeufe.append(
            m.VergleichslaufAus(
                versuch_id=versuch_id,
                name=str(g.stammdaten["versuch"]),
                pruefstand=str(g.stammdaten["pruefstand"]),
                pruefbericht=stand.text,
                freigegeben=stand.freigegeben,
            )
        )
    return laeufe


def vergleiche(sitzung: Session, vergleich_id: int | None = None) -> list[m.VergleichAus]:
    """Die abgelegten Vergleiche, der jüngste zuerst."""
    abfrage = select(Vergleich).order_by(Vergleich.nummer.desc())
    if vergleich_id is not None:
        abfrage = abfrage.where(Vergleich.id == vergleich_id)
    ergebnis = []
    for v in sitzung.scalars(abfrage):
        versuch_ids = laeufe_des_vergleichs(sitzung, v.id)
        heute = lage_des_vergleichs(sitzung, versuch_ids).grundlage
        juengste = fassungen_der_reihe(sitzung, Reihe("vergleich", v.id))[0]
        ergebnis.append(
            m.VergleichAus(
                id=v.id,
                kennung=kennung_des_vergleichs(v.nummer),
                laeufe=_laeufe(sitzung, versuch_ids),
                angelegt_am=v.angelegt_am,
                angelegt_von=v.angelegt_von,
                fassung=juengste.nummer,
                stand=_stand(juengste, juengste, heute),
                aktuell=juengste.grundlage == heute,
            )
        )
    return ergebnis
