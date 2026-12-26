"""Was die Wege der Schnittstelle brauchen: Umgebung, Sitzung der Datenbank und die Person.

Ein Weg nennt die Rolle, die er braucht, als Typ seiner Person: «person: Pruefend».
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.handelnd import Rolle
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle.live import Verteiler
from pruefdaten_schnittstelle.zugang import (
    FACHVERANTWORTUNG,
    PRUEFEN,
    VERWALTUNG,
    Person,
    Verfahren,
    Zugang,
    anmeldung,
    mit_rolle,
)


@dataclass(frozen=True)
class Zustand:
    """Womit die Anwendung gestartet wurde. Liegt an ihr als app.state.zustand."""

    zugriff: Zugriff
    verfahren: Verfahren
    verteiler: Verteiler

    @property
    def sitzungen(self) -> Sitzungen:
        return self.zugriff.sitzungen

    @property
    def speicher(self) -> Speicher:
        return self.zugriff.speicher


def _zustand(anfrage: Request) -> Zustand:
    zustand: Zustand = anfrage.app.state.zustand
    return zustand


Umgebung = Annotated[Zustand, Depends(_zustand)]


def _sitzung(umgebung: Umgebung) -> Iterator[Session]:
    with umgebung.sitzungen() as offen:
        yield offen


def _angemeldet(umgebung: Umgebung, zugang: Zugang) -> Person:
    return anmeldung(umgebung.verfahren)(zugang)


Lesend = Annotated[Session, Depends(_sitzung)]
Angemeldet = Annotated[Person, Depends(_angemeldet)]


def als(*rollen: Rolle) -> Callable[[Person], Person]:
    """Wer eine dieser Rollen hat. Mit ihr handelt die Person dann auch."""

    def person(wer: Angemeldet) -> Person:
        return mit_rolle(wer, *rollen)

    return person


Pruefend = Annotated[Person, Depends(als(PRUEFEN))]
# Berichte gehen von beiden Seiten hinaus, vom Labor und von der Fachverantwortung
Weitergebend = Annotated[Person, Depends(als(PRUEFEN, FACHVERANTWORTUNG))]
# Regeln vorschlagen: Prüfen sieht die Dateien, die keine Regel lesen kann
Vorschlagend = Annotated[Person, Depends(als(PRUEFEN, FACHVERANTWORTUNG))]
Fachlich = Annotated[Person, Depends(als(FACHVERANTWORTUNG))]
Verwaltend = Annotated[Person, Depends(als(VERWALTUNG))]


def oder_404[T](gefunden: T | None, was: str) -> T:
    if gefunden is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{was} gibt es nicht")
    return gefunden
