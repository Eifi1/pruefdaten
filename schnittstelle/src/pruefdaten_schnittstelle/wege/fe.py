"""FE-Rechnungen: anlegen, verfolgen, abbrechen."""

from fastapi import APIRouter, HTTPException, status

from pruefdaten_plattform.fe.auftrag import SchonBeendet, brich_ab, lege_an
from pruefdaten_plattform.fe.modell import Eingaben
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import fe as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import Lesend, Pruefend, Umgebung, oder_404

wege = APIRouter(prefix="/fe-rechnungen", tags=["FE-Rechnungen"])


def _verlauf(umgebung: Umgebung, rechnung_id: int) -> m.FeVerlauf:
    with umgebung.sitzungen() as s:
        return oder_404(abfragen.verlauf(s, rechnung_id), "Die FE-Rechnung")


@wege.get("")
def fe_rechnungen(s: Lesend) -> list[m.FeRechnungAus]:
    return abfragen.rechnungen(s)


@wege.post("")
def fe_rechnung_starten(umgebung: Umgebung, person: Pruefend, angaben: m.FeEin) -> m.FeVerlauf:
    """Stellt eine Rechnung in die Reihe. Rolle: pruefen."""
    eingaben = Eingaben(angaben.weg_mm, angaben.rueckweg_mm, angaben.netz, angaben.kleinste_weite)
    return _verlauf(umgebung, lege_an(umgebung.sitzungen, angaben.name, eingaben, person.wer))


@wege.get("/{rechnung_id}")
def fe_rechnung(umgebung: Umgebung, rechnung_id: int) -> m.FeVerlauf:
    """Die Rechnung mit jeder Iteration und jedem Inkrement, das der Solver schon gemeldet hat.

    Jede neue meldet /aenderungen, dann liest die Oberfläche hier neu.
    """
    return _verlauf(umgebung, rechnung_id)


@wege.post("/{rechnung_id}/abbruch")
def fe_rechnung_abbrechen(umgebung: Umgebung, person: Pruefend, rechnung_id: int) -> m.FeVerlauf:
    """Bricht die Rechnung ab. Rolle: pruefen."""
    try:
        brich_ab(umgebung.sitzungen, rechnung_id, person.wer)
    except LookupError as fehler:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
    except SchonBeendet as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    return _verlauf(umgebung, rechnung_id)
