"""Wer fragt an, und was darf diese Person?

Zwei Verfahren machen aus dem, was die Oberfläche bei jeder Anfrage mitschickt, eine Person:

  oidc.py    ein Token des Anmeldedienstes (OpenID Connect), so auch im Betrieb
  lokal.py   vier erfundene Personen, nur in der lokalen Entwicklung

Was die Person darf, entscheidet danach nur noch diese Datei. Jede Rolle, auch «lesen», kommt
aus dem Verfahren: Wer keine hat, sieht nur, wer er ist.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pruefdaten_plattform.handelnd import Handelnd

LESEN, PRUEFEN, FACHVERANTWORTUNG, VERWALTUNG = (
    "lesen",
    "pruefen",
    "fachverantwortung",
    "verwaltung",
)
ROLLEN = (LESEN, PRUEFEN, FACHVERANTWORTUNG, VERWALTUNG)


class NichtAngemeldet(Exception):
    """Der Zugang gilt nicht. Der Text ist für die Person, ohne Einzelheiten zur Prüfung."""


class DienstNichtErreichbar(Exception):
    """Ob der Zugang gilt, lässt sich gerade nicht prüfen."""


@dataclass(frozen=True)
class Person:
    name: str
    rollen: frozenset[str]
    kennung: str  # eindeutig und unveränderlich, anders als der Name
    gruppen: tuple[str, ...] = ()  # wie der Anmeldedienst sie nennt
    gilt_bis: datetime | None = None
    handelt_als: str | None = None  # die Rolle, die ein Weg verlangt hat

    @property
    def wer(self) -> Handelnd:
        """Was zu einer Handlung festgehalten wird."""
        return Handelnd(self.name, self.kennung, self.handelt_als)


@dataclass(frozen=True)
class Verfahren:
    """Wie man sich anmeldet und wie die Schnittstelle das prüft."""

    art: Literal["oidc", "lokal"]
    pruefe: Callable[[str], Person]  # NichtAngemeldet oder DienstNichtErreichbar
    # Was die Oberfläche braucht, um anzumelden. Geht ohne Anmeldung hinaus
    aussteller: str | None = None
    client: str | None = None
    umfang: str | None = None
    personen: Mapping[str, Person] | None = None
    # Welche Gruppe des Anmeldedienstes welche Rolle gibt, zum Nachsehen
    zuordnung: Mapping[str, str] | None = None


_zugang = HTTPBearer(auto_error=False, description="Token des Anmeldedienstes")
type Zugang = Annotated[HTTPAuthorizationCredentials | None, Depends(_zugang)]


def anmeldung(verfahren: Verfahren) -> Callable[[Zugang], Person]:
    """Die Abhängigkeit, die aus einer Anfrage die Person macht. Ohne gültigen Zugang: 401."""

    def person(zugang: Zugang) -> Person:
        try:
            if zugang is None:
                raise NichtAngemeldet("Nicht angemeldet")
            return verfahren.pruefe(zugang.credentials)
        except NichtAngemeldet as fehler:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, str(fehler), headers={"WWW-Authenticate": "Bearer"}
            ) from fehler
        except DienstNichtErreichbar as fehler:
            # Nicht 401: Die Oberfläche würde sonst abmelden, obwohl der Zugang vielleicht gilt
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(fehler)) from fehler

    return person


def pruefe_rolle(person: Person, rolle: str) -> None:
    if rolle not in person.rollen:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Dafür braucht es die Rolle «{rolle}»")


def mit_rolle(person: Person, *rollen: str) -> Person:
    """Die Person, wie sie mit der ersten passenden Rolle handelt. 403, wenn keine passt."""
    for rolle in rollen:
        if rolle in person.rollen:
            return replace(person, handelt_als=rolle)
    pruefe_rolle(person, rollen[0])  # meldet, was fehlt
    raise AssertionError("unerreichbar")
