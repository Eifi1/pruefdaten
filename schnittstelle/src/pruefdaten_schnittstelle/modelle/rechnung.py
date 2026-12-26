"""Die Formen der Antworten zu den Rechenvorschriften und ihrem Quelltext."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class GeaenderteRechnung(BaseModel):
    bezeichnung: str
    art: Literal["neu", "geaendert", "entfallen"]


class Rechenvorschrift(BaseModel):
    version: str
    installiert: bool
    freigegeben_am: datetime | None
    freigegeben_von: str | None
    bemerkung: str | None
    dateien: int  # Messdateien, deren gültige Fassung mit dieser Version gerechnet ist
    quelltext: bool  # Ihr Quelltext lässt sich ansehen
    vorige: str | None  # die Version davor
    # Was sie anders rechnet als die vorige; null: nicht bekannt oder keine vorige
    aenderungen: list[GeaenderteRechnung] | None


class Quelldatei(BaseModel):
    name: str
    inhalt: str


class Stelle(BaseModel):
    """Wo in einer Datei ein Kennwert gerechnet wird, Zeilen ab 1."""

    kennwert: str
    bezeichnung: str
    datei: str
    name: str
    von: int
    bis: int


class Quelltext(BaseModel):
    version: str
    # abgelegt: beim ersten Rechnen festgehalten. installiert: noch nicht festgehalten, der
    # Text ist der installierte. Das nächste Rechnen mit der Version hält ihn fest.
    herkunft: Literal["abgelegt", "installiert"]
    abgelegt_am: datetime | None
    # Die installierte Fachlogik trägt dieselbe Version, aber einen anderen Quelltext. Die
    # Plattform rechnet dann nicht, bis die Version erhöht ist.
    weicht_ab: bool
    dateien: list[Quelldatei]
    stellen: list[Stelle]


class BetroffenerVersuch(BaseModel):
    id: int
    name: str


class Auswirkung(BaseModel):
    """Was nachzurechnen wäre, wenn sich diese Rechnung änderte."""

    name: str
    bezeichnung: str
    braucht: list[str]  # Signale. Leer: rechnet an jeder Datei
    dateien: int
    beispiel: int | None  # Nummer der jüngsten betroffenen Messdatei
    versuche: list[BetroffenerVersuch]


class Freigabe(BaseModel):
    bemerkung: str | None = None


class Rechenvorschriften(BaseModel):
    installiert: str
    geprueft: int  # Messdateien mit Status «geprüft»
    # Dateien, deren sichtbare Werte die installierte Version ersetzt, auch schon gerechnete
    betroffen: int
    nicht_nachgerechnet: int  # davon mit der installierten Version noch nachzurechnen
    # Was die installierte Version anders rechnet als die freigegebene; null: nicht bekannt
    aenderungen: list[GeaenderteRechnung] | None
    versionen: list[Rechenvorschrift]
