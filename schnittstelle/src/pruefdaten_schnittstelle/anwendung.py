"""Die Schnittstelle: setzt die Wege der Themen zu einer Anwendung zusammen.

Lesen darf jede angemeldete Person mit der Rolle «lesen». Was etwas auslöst, nennt die Rolle,
die es braucht. Der Eingang für die Meldungen des Speichers hängt mit an dieser Anwendung. Er
braucht keine Anmeldung: Eine Meldung stösst nur an, verbucht wird der Stand des Speichers.
"""

import functools
from typing import Any

from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.aenderungen import hoere, melde
from pruefdaten_plattform import eingang
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_schnittstelle.abhaengigkeiten import Zustand, als
from pruefdaten_schnittstelle.live import Quelle, Verteiler
from pruefdaten_schnittstelle.wege import (
    anmeldung,
    dateien,
    pruefberichte,
    rechenvorschriften,
    regeln,
    stand,
    versuche,
)
from pruefdaten_schnittstelle.zugang import LESEN, Verfahren

THEMEN = (stand, dateien, versuche, pruefberichte, rechenvorschriften, regeln)


def anwendung(
    sitzungen: sessionmaker[Session],
    speicher: Speicher,
    bucket: str,
    verfahren: Verfahren,
    aenderungen: Quelle | None = None,
) -> FastAPI:
    """Die Schnittstelle. aenderungen ersetzt in Tests das Hören auf die Datenbank."""
    app = FastAPI(
        title="pruefdaten: Schnittstelle",
        description="Buchführung und Kennwerte der Messdateien für die Oberfläche",
        version="1",
    )
    app.include_router(
        eingang.wege(
            bucket,
            functools.partial(verbuche, sitzungen, speicher),
            functools.partial(verbuche_bericht, sitzungen, speicher),
            functools.partial(melde, sitzungen),
        )
    )
    app.state.zustand = Zustand(
        sitzungen=sitzungen,
        speicher=speicher,
        verfahren=verfahren,
        verteiler=Verteiler(
            aenderungen
            or (lambda: hoere(sitzungen.kw["bind"].url.render_as_string(hide_password=False)))
        ),
    )
    app.include_router(anmeldung.wege, prefix="/api")
    gelesen = APIRouter(prefix="/api", dependencies=[Depends(als(LESEN))])
    for thema in THEMEN:
        gelesen.include_router(thema.wege)
    app.include_router(gelesen)
    return app


def beschreibung(app: FastAPI) -> dict[str, Any]:
    """Die Beschreibung der Schnittstelle, aus der die Typen der Oberfläche entstehen."""
    return app.openapi()
