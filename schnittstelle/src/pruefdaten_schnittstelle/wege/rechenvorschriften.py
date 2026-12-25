"""Rechenvorschriften: Versionen, Quelltext, Freigabe."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import rechenvorschriften as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import Fachlich, Lesend, Umgebung, oder_404

wege = APIRouter()


@wege.get("/rechenvorschriften", tags=["Rechenvorschriften"])
def rechenvorschriften(s: Lesend) -> m.Rechenvorschriften:
    return abfragen.rechenvorschriften(s)


@wege.get("/rechenvorschriften/{version}/quelltext", tags=["Rechenvorschriften"])
def quelltext(s: Lesend, version: str) -> m.Quelltext:
    """Wie eine Version rechnet: ihre Dateien und wo darin welcher Kennwert entsteht."""
    return oder_404(abfragen.quelltext(s, version), f"Den Quelltext der Version {version}")


@wege.post("/rechenvorschriften/{version}/freigabe", tags=["Rechenvorschriften"])
def freigabe(
    umgebung: Umgebung, person: Fachlich, s: Lesend, version: str, angaben: m.Freigabe
) -> m.Rechenvorschriften:
    """Gibt eine Version frei. Rolle: fachverantwortung.

    Freigeben lässt sich nur eine Version, mit der schon gerechnet wurde.
    """
    bekannt = s.scalars(select(Vorschrift).where(Vorschrift.version == version)).one_or_none()
    oder_404(bekannt, f"Die Version {version}")
    if not gib_frei(umgebung.sitzungen, version, person.wer, bemerkung=angaben.bemerkung):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Version {version} ist schon freigegeben")
    s.expire_all()
    return abfragen.rechenvorschriften(s)
