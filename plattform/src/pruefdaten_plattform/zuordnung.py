"""Zu welchem Versuch eine Messdatei gehört. Es steht in ihrem Dateikopf."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Pruefstand, Versuch
from pruefdaten_plattform.untersuchen import Stammdaten


def _versuch(sitzung: Session, pruefstand_id: int, s: Stammdaten) -> Versuch:
    """Legt den Versuch an. Besteht er schon, bleiben Auftrag, Projekt und Prüfling stehen:

    Sie werden in der Datenbank gepflegt und nicht von der nächsten Datei überschrieben. Die
    geplante Länge kommt dazu, sobald eine Datei sie nennt.
    """
    gesucht = select(Versuch).where(
        Versuch.pruefstand_id == pruefstand_id, Versuch.name == s.versuch
    )
    versuch = sitzung.scalars(gesucht).one_or_none()
    if versuch is None:
        sitzung.execute(
            insert(Versuch)
            .values(
                pruefstand_id=pruefstand_id,
                name=s.versuch,
                auftrag=s.auftrag,
                projekt=s.projekt,
                pruefling=s.pruefling,
                lastzyklen_geplant=s.lastzyklen_geplant,
            )
            .on_conflict_do_nothing()
        )
        versuch = sitzung.scalars(gesucht).one()
    if versuch.lastzyklen_geplant is None and s.lastzyklen_geplant is not None:
        versuch.lastzyklen_geplant = s.lastzyklen_geplant
    return versuch


def ordne_zu(sitzung: Session, datei: Datei, s: Stammdaten) -> Versuch:
    sitzung.get_one(Pruefstand, datei.pruefstand_id).messprogramm = s.messprogramm
    versuch = _versuch(sitzung, datei.pruefstand_id, s)
    datei.versuch_id = versuch.id
    datei.lastzyklus = s.lastzyklus
    datei.startzeit = s.startzeit
    return versuch
