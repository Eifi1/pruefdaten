"""Zwischen den Personen wechseln, ohne sich neu anzumelden. Nur in der lokalen Entwicklung.

Ohne Anmeldung gibt dieser Weg die Kennwörter aller Personen heraus. Darum braucht es zwei
Dinge: die Einstellung SCHNITTSTELLE_PERSONENWECHSEL=ja, die nur make entwicklung setzt, und
eine Datenbank auf diesem Rechner. Ist die Einstellung gesetzt und die Datenbank woanders,
startet die Schnittstelle nicht. Ohne die Einstellung gibt es den Weg nicht.

Gewechselt wird das Kennwort, das die Oberfläche mitschickt. Die Rollen setzt weiterhin die
Schnittstelle durch, wie nach einer Anmeldung.
"""

import os

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel
from sqlalchemy import make_url

from pruefdaten_datenbank.verbindung import adresse
from pruefdaten_schnittstelle.zugang import Person

EINSTELLUNG = "SCHNITTSTELLE_PERSONENWECHSEL"
_DIESER_RECHNER = {"localhost", "127.0.0.1", "::1"}


class Zugang(BaseModel):
    name: str
    rollen: list[str]
    kennwort: str


def erlaubt() -> bool:
    """Ob der Wechsel gilt. SystemExit, wenn er verlangt ist, wo er nicht sein darf."""
    if os.environ.get(EINSTELLUNG) != "ja":
        return False
    if make_url(adresse()).host not in _DIESER_RECHNER:
        raise SystemExit(f"{EINSTELLUNG} geht nur mit einer Datenbank auf diesem Rechner")
    return True


def ergaenze(app: FastAPI, personen: dict[str, Person]) -> None:
    # Nicht in der Beschreibung: Der Weg gehört nicht zur Schnittstelle
    wege = APIRouter(prefix="/api/entwicklung", include_in_schema=False)

    @wege.get("/personen")
    def alle() -> list[Zugang]:
        return [
            Zugang(name=p.name, rollen=sorted(p.rollen), kennwort=k) for k, p in personen.items()
        ]

    app.include_router(wege)
