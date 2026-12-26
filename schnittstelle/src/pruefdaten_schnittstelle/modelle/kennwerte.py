"""Kennwerte, Kollektive und Verläufe."""

from datetime import datetime

from pydantic import BaseModel

from pruefdaten_schnittstelle.modelle.dateien import VersuchKurz


class Herkunft(BaseModel):
    """Woraus ein Kennwert entstanden ist."""

    datei_id: int
    schluessel: str
    fassung: int
    sha256: str
    version: str
    freigegeben_am: datetime | None
    berechnet_am: datetime
    sichtbar: bool  # das sind die Werte, die das Labor in den Sichten sieht


class Gerechnet(BaseModel):
    fassung: int
    version: str
    freigegeben: bool


class Zusatzwert(BaseModel):
    wert: float
    einheit: str


class Kanalkennwerte(BaseModel):
    signal: str
    messgroesse: str
    einheit: str
    art: str
    minimum: float
    maximum: float
    mittelwert: float
    anzahl_werte: int
    zusatz: dict[str, Zusatzwert]


class RegelgueteAus(BaseModel):
    regelkreis: str
    einheit: str
    mae: float
    rmse: float
    groesste_abweichung: float
    r2: float | None
    anzahl_werte: int


class Dateikennwerte(BaseModel):
    dauer_s: float
    abtastrate_hz: float
    anzahl_schwingspiele: int | None
    steifigkeit_n_je_mm: float | None
    arbeit_j: float | None


class KennwerteAus(BaseModel):
    herkunft: Herkunft
    datei: Dateikennwerte
    kanaele: list[Kanalkennwerte]
    regelguete: list[RegelgueteAus]
    gerechnet: list[Gerechnet]  # alle Fassungen und Versionen, zu denen es Kennwerte gibt


class Klasse(BaseModel):
    nummer: int
    untergrenze: float
    obergrenze: float


class Zelle(BaseModel):
    von: int  # Nummer der Klasse
    nach: int
    anzahl: int


class KollektivAus(BaseModel):
    signal: str
    einheit: str
    grenzen_fassung: int | None
    klassen: list[Klasse]
    zellen: list[Zelle]
    summe: int
    messdateien: int  # so viele Messdateien sind zusammengezählt


class VersuchZeile(VersuchKurz):
    pruefstand: str
    messprogramm: str | None
    dateien: int
    geprueft: int
    quarantaene: int
    erster_start: datetime | None
    letzter_start: datetime | None
    vergleichbar: bool  # hat freigegebene Kennwerte


class Groesse(BaseModel):
    schluessel: str  # z. B. kraft_ist.maximum
    gruppe: str
    bezeichnung: str
    einheit: str


class Verlaufspunkt(BaseModel):
    datei_id: int
    lastzyklus: int | None
    startzeit: datetime | None
    fassung: int
    version: str
    werte: dict[str, float | None]


class Verlauf(BaseModel):
    versuch: VersuchZeile
    groessen: list[Groesse]
    punkte: list[Verlaufspunkt]
