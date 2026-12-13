"""Wer fragt an, und was darf diese Person?

Im Betrieb meldet sich eine Person über das Firmenkonto an, und die Rollen kommen aus
dessen Gruppen. Das ist hier nicht nachgebaut. Stattdessen steht in der Einstellung
SCHNITTSTELLE_ZUGAENGE je Person ein Kennwort, das die Oberfläche bei jeder Anfrage
mitschickt. Die Prüfung der Rollen sitzt an einer Stelle und bliebe dieselbe.
"""

import hmac
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

LESEN, PRUEFEN, FACHVERANTWORTUNG, VERWALTUNG = (
    "lesen",
    "pruefen",
    "fachverantwortung",
    "verwaltung",
)
ROLLEN = (LESEN, PRUEFEN, FACHVERANTWORTUNG, VERWALTUNG)


@dataclass(frozen=True)
class Person:
    name: str
    rollen: frozenset[str]


def personen_aus(einstellung: str) -> dict[str, Person]:
    """Liest {"<Kennwort>": {"name": "…", "rollen": ["pruefen"]}}. Lesen hat jede Person."""
    personen: dict[str, Person] = {}
    for kennwort, angaben in json.loads(einstellung).items():
        rollen = frozenset(angaben.get("rollen", [])) | {LESEN}
        unbekannt = rollen - set(ROLLEN)
        if unbekannt:
            raise ValueError(
                f"Unbekannte Rolle bei {angaben['name']}: {', '.join(sorted(unbekannt))}"
            )
        if len(kennwort) < 16:
            raise ValueError(f"Das Kennwort von {angaben['name']} ist kürzer als 16 Zeichen")
        personen[kennwort] = Person(angaben["name"], rollen)
    return personen


_kennwort = HTTPBearer(auto_error=False, description="Kennwort der Person")
type Kennwort = Annotated[HTTPAuthorizationCredentials | None, Depends(_kennwort)]


def anmeldung(personen: dict[str, Person]) -> Callable[[Kennwort], Person]:
    """Die Abhängigkeit, die aus einer Anfrage die Person macht. Ohne gültiges Kennwort: 401."""

    def person(kennwort: Kennwort) -> Person:
        gefunden = None
        if kennwort is not None:
            for bekannt, wer in personen.items():
                # Alle vergleichen, damit die Dauer nichts über einen Treffer verrät
                if hmac.compare_digest(bekannt.encode(), kennwort.credentials.encode()):
                    gefunden = wer
        if gefunden is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Nicht angemeldet",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return gefunden

    return person


def pruefe_rolle(person: Person, rolle: str) -> None:
    if rolle not in person.rollen:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Dafür braucht es die Rolle «{rolle}»")
