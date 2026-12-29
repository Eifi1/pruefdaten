"""FE-Rechnungen und ihr Fortschritt."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from pruefdaten_datenbank.werte import FeNetz, FeStatus

# Der Prüfkörper ist 60 mm lang. Mehr Weg bildet das Modell nicht sinnvoll ab.
Weg = Annotated[float, Field(ge=-40, le=20)]


class FeEin(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    weg_mm: Weg
    rueckweg_mm: Weg | None = None
    netz: FeNetz = "mittel"
    kleinste_weite: Annotated[float, Field(ge=1e-6, le=0.5)] = 1e-5

    @model_validator(mode="after")
    def _bewegt_sich(self) -> Self:
        if self.weg_mm == 0:
            raise ValueError("Der Weg darf nicht 0 sein")
        return self


class FeRechnungAus(BaseModel):
    id: int
    name: str
    weg_mm: float
    rueckweg_mm: float | None
    netz: FeNetz
    kleinste_weite: float
    status: FeStatus
    solver: str | None
    rechnet_auf: str | None  # dieser Rechner, oder Auftrag und Knoten im Cluster
    fehler: str | None
    angelegt_am: datetime
    angelegt_von: str
    begonnen_am: datetime | None
    gemeldet_am: datetime | None
    beendet_am: datetime | None
    abbruch_von: str | None
    schritte: int
    modellzeit: float  # erreicht mit dem letzten konvergierten Inkrement
    modellzeit_gesamt: float
    iterationen: int


class FeIterationAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nummer: int
    schritt: int
    inkrement: int
    versuch: int
    iteration: int
    kontaktelemente: int
    restkraft_prozent: float | None
    korrektur_prozent: float | None
    restkraft_knoten: int | None
    restkraft_richtung: int | None  # 1, 2, 3 für x, y, z


class FeKnoten(BaseModel):
    """Ein Knoten und wo er vor der Verformung liegt. z läuft entlang des Stabs."""

    nummer: int
    x: float
    y: float
    z: float


class FeZustandAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kraft_n: float
    weg_mm: float
    spannung_mpa: float
    dehnung_prozent: float


class FePunkt(BaseModel):
    x: float
    z: float
    ux: float
    uz: float
    spannung_mpa: float


class FeFeldAus(BaseModel):
    """Die Vorderseite, Reihe um Reihe von unten nach oben."""

    schritt: int
    modellzeit: float
    je_reihe: int
    punkte: list[FePunkt]


class FeInkrementAus(BaseModel):
    nummer: int
    schritt: int
    inkrement: int
    versuch: int
    konvergiert: bool
    iterationen: int
    modellzeit: float
    schrittzeit: float
    weite: float
    zeit: datetime
    zustand: FeZustandAus | None  # nur, wenn es konvergiert ist


class FeVerlauf(BaseModel):
    """Eine Rechnung mit allem, was der Solver bisher gemeldet hat."""

    rechnung: FeRechnungAus
    iterationen: list[FeIterationAus]
    inkremente: list[FeInkrementAus]
    felder: list[FeFeldAus]
    # Wo die Restkraft in der jüngsten Iteration am grössten ist
    groesste_restkraft: FeKnoten | None
    grenze_restkraft_prozent: float
    grenze_korrektur_prozent: float
