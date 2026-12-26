"""Versuche: Verlauf, Kollektiv, Stammdaten und eigene Grenzen."""

from fastapi import APIRouter, HTTPException, status

from pruefdaten_plattform.betrieb.profillauf import GRENZEN
from pruefdaten_plattform.pflege import GrenzWerte, pflege_versuch, setze_grenze
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import kennwerte as werte
from pruefdaten_schnittstelle.abfragen import versuche as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import Fachlich, Lesend, Pruefend, Umgebung, oder_404
from pruefdaten_schnittstelle.zugang import Person

wege = APIRouter()


@wege.get("/versuche", tags=["Versuche"])
def versuche(s: Lesend) -> list[m.VersuchZeile]:
    return abfragen.versuche(s)


@wege.patch("/versuche/{versuch_id}", tags=["Versuche"])
def versuch_pflegen(
    umgebung: Umgebung, person: Pruefend, s: Lesend, versuch_id: int, angaben: m.Stammdaten
) -> m.VersuchZeile:
    """Berichtigt Auftrag, Projekt, Prüfling oder geplante Länge. Rolle: pruefen.

    Nur genannte Felder ändern sich. Jede Änderung steht in /aenderungen.
    """
    try:
        pflege_versuch(
            umgebung.sitzungen,
            versuch_id,
            person.wer,
            angaben.model_dump(include=angaben.model_fields_set),
        )
    except LookupError as fehler:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
    s.expire_all()
    return oder_404(next(iter(abfragen.versuche(s, versuch_id)), None), f"Der Versuch {versuch_id}")


@wege.get("/versuche/{versuch_id}/aenderungen", tags=["Versuche"])
def versuch_aenderungen(s: Lesend, versuch_id: int) -> list[m.AenderungAus]:
    return abfragen.aenderungen(s, versuch_id)


@wege.put("/versuche/{versuch_id}/grenzen/{regelkreis}", tags=["Versuche"])
def grenze_setzen(
    umgebung: Umgebung, person: Fachlich, versuch_id: int, regelkreis: str, angaben: m.GrenzeEin
) -> list[m.AenderungAus]:
    """Eigene Grenze der Regelgüte für diesen Versuch. Rolle: fachverantwortung."""
    return _grenze(umgebung, person, versuch_id, regelkreis, GrenzWerte(**angaben.model_dump()))


@wege.delete("/versuche/{versuch_id}/grenzen/{regelkreis}", tags=["Versuche"])
def grenze_zuruecksetzen(
    umgebung: Umgebung, person: Fachlich, versuch_id: int, regelkreis: str
) -> list[m.AenderungAus]:
    """Wieder die übliche Grenze aus dem Verzeichnis. Rolle: fachverantwortung."""
    return _grenze(umgebung, person, versuch_id, regelkreis, None)


def _grenze(
    umgebung: Umgebung, person: Person, versuch_id: int, regelkreis: str, werte: GrenzWerte | None
) -> list[m.AenderungAus]:
    if regelkreis not in {g.regelkreis for g in GRENZEN}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Den Regelkreis {regelkreis} gibt es nicht")
    try:
        setze_grenze(umgebung.sitzungen, versuch_id, regelkreis, person.wer, werte)
    except LookupError as fehler:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
    with umgebung.sitzungen() as s:
        return abfragen.aenderungen(s, versuch_id)


@wege.get("/versuche/{versuch_id}/verlauf", tags=["Versuche"])
def verlauf(s: Lesend, versuch_id: int) -> m.Verlauf:
    """Kennwerte je Lastzyklus, wie das Labor sie sieht."""
    return oder_404(abfragen.verlauf(s, versuch_id), "Den Versuch")


@wege.get("/versuche/{versuch_id}/kollektiv", tags=["Versuche"])
def kollektiv_des_versuchs(s: Lesend, versuch_id: int, signal: str = "kraft_ist") -> m.KollektivAus:
    """Die Kollektive aller Lastzyklen zusammengezählt."""
    return oder_404(
        werte.kollektiv_des_versuchs(s, versuch_id, signal), "Ein Kollektiv zu diesem Signal"
    )
