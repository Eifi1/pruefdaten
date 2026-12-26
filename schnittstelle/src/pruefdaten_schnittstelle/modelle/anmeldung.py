"""Wer angemeldet ist, und was diese Person getan hat."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from pruefdaten_plattform.handelnd import Rolle


class LokalePerson(BaseModel):
    name: str
    rollen: list[Rolle]
    zugang: str


class Anmeldung(BaseModel):
    """Wie sich die Oberfläche anmeldet: über einen Anmeldedienst (oidc) oder in der lokalen
    Entwicklung als eine der erfundenen Personen (lokal)."""

    art: Literal["oidc", "lokal"]
    aussteller: str | None
    client: str | None
    umfang: str | None
    personen: list[LokalePerson]


class Gruppe(BaseModel):
    name: str  # wie sie beim Anmeldedienst heisst
    rolle: Rolle | None  # welche Rolle sie hier gibt


class Ich(BaseModel):
    name: str
    kennung: str  # eindeutig und unveränderlich, steht neben jeder Handlung
    rollen: list[Rolle]
    gruppen: list[Gruppe]
    gilt_bis: datetime | None
    aussteller: str | None  # der Anmeldedienst, None in der lokalen Entwicklung


class Handlung(BaseModel):
    zeit: datetime
    was: str
    verweis: str
    name: str  # wie die Person damals hiess
    rolle: Rolle | None  # bei Freigaben: mit welcher Rolle
