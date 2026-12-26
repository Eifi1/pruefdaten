"""Prüfberichte, abgelegte Vergleiche und wer welche Fassung bekam."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class WeitergabeAus(BaseModel):
    """Eine Fassung ging an einen Kunden, oder er braucht sie nicht (dann sagt bemerkung warum)."""

    id: int
    empfaenger: str
    art: Literal["weitergegeben", "nicht_noetig"]
    am: date
    bemerkung: str | None
    erfasst_am: datetime
    erfasst_von: str


class WeitergabeEin(BaseModel):
    empfaenger: Annotated[str, Field(min_length=1, max_length=200)]
    art: Literal["weitergegeben", "nicht_noetig"] = "weitergegeben"
    am: date | None = None  # ohne Angabe heute
    bemerkung: Annotated[str | None, Field(max_length=500)] = None


class PruefberichtAus(BaseModel):
    """Eine Fassung des Berichts zu einem Dauerlauf oder zu einem Vergleich.

    stand: entwurf (jüngste Fassung, zeigt den heutigen Stand, wartet auf Freigabe),
    freigegeben, oder ueberholt (Entwurf, den es nicht mehr freizugeben gibt).
    """

    id: int
    nummer: int
    stand: Literal["entwurf", "freigegeben", "ueberholt"]
    aktuell: bool  # zeigt den heutigen Stand der Daten
    vorlage: str
    erstellt_am: datetime
    erstellt_von: str
    freigegeben_am: datetime | None
    freigegeben_von: str | None
    freigegeben_kennung: str | None  # leer bei Freigaben, bevor es Kennungen gab
    freigegeben_rolle: str | None
    bemerkung: str | None
    sha256: str | None  # des freigegebenen PDF
    weitergaben: list[WeitergabeAus]


class AusstehendAus(BaseModel):
    """Ein Kunde, der noch mit einer älteren Fassung arbeitet."""

    empfaenger: str
    hat: int | None  # die Fassung, die er zuletzt bekommen hat
    gilt: int  # die jüngste freigegebene, die ihm fehlt


class Pruefberichte(BaseModel):
    berichte: list[PruefberichtAus]  # die jüngste Fassung zuerst
    hindernis: str | None  # warum sich heute keine Fassung erstellen lässt
    neu_sinnvoll: bool  # eine neue Fassung sähe anders aus als die jüngste
    # Alle geplanten Lastzyklen sind ausgewertet. Den Prüfbericht zu einem Dauerlauf erstellt
    # dann die Steuerung von selbst
    fertig: bool
    fehlend: str  # Lastzyklen ohne Kennwerte, «4, 7–9». Bei einem Vergleich leer
    ausstehend: list[AusstehendAus]


class PruefberichtFreigabe(BaseModel):
    bemerkung: Annotated[str | None, Field(max_length=500)] = None


class VergleichEin(BaseModel):
    versuch_ids: list[int]  # der erste ist der Bezug


class VergleichAbgelegt(BaseModel):
    id: int
    neu: bool  # False: Er liegt schon mit dem heutigen Stand da


class VergleichslaufAus(BaseModel):
    versuch_id: int
    name: str
    pruefstand: str
    pruefbericht: str  # «Fassung 2 freigegeben»
    freigegeben: bool  # der heutige Prüfbericht des Laufs


class VergleichAus(BaseModel):
    """Ein abgelegter Vergleich mit seiner jüngsten Fassung."""

    id: int
    kennung: str
    laeufe: list[VergleichslaufAus]  # der Bezug zuerst
    angelegt_am: datetime
    angelegt_von: str
    fassung: int
    stand: Literal["entwurf", "freigegeben", "ueberholt"]
    aktuell: bool
