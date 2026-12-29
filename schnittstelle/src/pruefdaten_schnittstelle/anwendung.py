"""Die Schnittstelle: setzt die Wege der Themen zu einer Anwendung zusammen.

Lesen darf jede angemeldete Person mit der Rolle «lesen». Was etwas auslöst, nennt die Rolle,
die es braucht. Der Eingang für die Meldungen des Speichers hängt mit an dieser Anwendung. Er
braucht keine Anmeldung: Eine Meldung stösst nur an, verbucht wird der Stand des Speichers.
"""

import functools
from typing import Any

from fastapi import APIRouter, Depends, FastAPI

from pruefdaten_datenbank.aenderungen import hoere, melde
from pruefdaten_datenbank.verbindung import adresse_von
from pruefdaten_plattform import eingang
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle.abhaengigkeiten import Zustand, als
from pruefdaten_schnittstelle.live import Quelle, Verteiler
from pruefdaten_schnittstelle.wege import (
    anmeldung,
    dateien,
    fe,
    pruefberichte,
    rechenvorschriften,
    regeln,
    stand,
    versuche,
)
from pruefdaten_schnittstelle.zugang import LESEN, Verfahren

# Nur für Wege, die weder Buchführung noch Speicher brauchen: Beschreibung und Anmeldung
OHNE_ZUGRIFF = Zugriff(None, None)  # type: ignore[arg-type]

THEMEN = (stand, dateien, versuche, pruefberichte, rechenvorschriften, regeln, fe)


def anwendung(
    zugriff: Zugriff,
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
            functools.partial(verbuche, zugriff),
            functools.partial(verbuche_bericht, zugriff),
            functools.partial(melde, zugriff.sitzungen),
        )
    )
    app.state.zustand = Zustand(
        zugriff=zugriff,
        verfahren=verfahren,
        verteiler=Verteiler(aenderungen or (lambda: hoere(adresse_von(zugriff.sitzungen)))),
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
