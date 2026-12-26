"""Die Regeln der Messprogramme und ihre Fassungen."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Zuordnung(BaseModel):
    kanal: str
    signal: str
    pflicht: bool
    feste_einheit: str | None = None  # gilt vor dem, was am Kanal steht


class Fassungsangaben(BaseModel):
    """Woher eine Regel kommt: ihre Fassung und wer sie freigegeben hat."""

    id: int
    fassung: int
    freigegeben_von: str | None
    freigegeben_am: datetime | None
    bemerkung: str | None


class AusnahmeAus(BaseModel):
    """Was an einem Prüfstand anders ist als in der Regel seines Programms."""

    pruefstand: str
    kanaele: dict[str, str]
    ohne: list[str]
    feste_einheiten: dict[str, str]
    herkunft: Fassungsangaben


class Messprogramm(BaseModel):
    name: str
    gruppe: str
    einheit_steht_in: str | None
    kanaele: list[Zuordnung]
    ohne: list[str]  # bekannte Kanäle, die nicht verwendet werden
    stammdaten: dict[str, str]
    herkunft: Fassungsangaben
    ausnahmen: list[AusnahmeAus]


class SignalAus(BaseModel):
    signal: str
    messgroesse: str
    einheit: str
    rolle: str | None
    art: str


class Umrechnung(BaseModel):
    messgroesse: str
    einheit: str
    faktor: float
    versatz: float


class Klassierung(BaseModel):
    messgroesse: str
    einheit: str
    fassung: int
    klassenbreite: float
    groesster_betrag: float
    hysterese: float


class GrundregelInhalt(BaseModel):
    """Woran ein Messprogramm erkannt wird und was seine Kanäle bedeuten."""

    gruppe: str
    kanaele: dict[str, str]  # Kanal in der Datei -> Signal
    pflicht: list[str]
    stammdaten: dict[str, str]  # einheitlicher Name -> Eigenschaft im Dateikopf
    einheit: str | None = None  # Eigenschaft des Kanals mit seiner Einheit
    ohne: list[str] = []
    feste_einheiten: dict[str, str] = {}


class AusnahmeInhalt(BaseModel):
    """Was an einem Prüfstand anders ist."""

    kanaele: dict[str, str] = {}
    ohne: list[str] = []
    feste_einheiten: dict[str, str] = {}


class VorschlagEin(BaseModel):
    """Ohne Prüfstand eine Grundregel, mit Prüfstand eine Ausnahme."""

    messprogramm: str
    pruefstand: str | None = None
    grundregel: GrundregelInhalt | None = None
    ausnahme: AusnahmeInhalt | None = None
    bemerkung: str | None = None


class RegelFassung(BaseModel):
    id: int
    messprogramm: str
    pruefstand: str | None
    fassung: int
    stand: Literal["vorschlag", "freigegeben", "abgeloest", "verworfen"]
    grundregel: GrundregelInhalt | None
    ausnahme: AusnahmeInhalt | None
    vorgeschlagen_von: str
    vorgeschlagen_am: datetime
    freigegeben_von: str | None
    freigegeben_am: datetime | None
    bemerkung: str | None


class Lesart(BaseModel):
    """Wie eine Regel den Aufbau einer Datei liest."""

    programm: str | None
    fehler: str | None
    signale: list[str]
    ohne_zuordnung: list[str]
    einheiten: dict[str, str]
    stammdaten: dict[str, str | float | None]


class Gelesen(BaseModel):
    datei_id: int
    schluessel: str
    pruefstand: str
    vorher: Lesart
    nachher: Lesart
    aendert: bool


class Vorschau(BaseModel):
    regel: RegelFassung
    dateien: list[Gelesen]
    ohne_aufbau: int  # betroffen, aber noch ohne festgehaltenen Aufbau


class RegelFreigabe(BaseModel):
    bemerkung: str | None = None


class RegelFreigegeben(BaseModel):
    regel: RegelFassung
    angestossen: int  # Dateien, die neu untersucht werden


class OhneZuordnung(BaseModel):
    """Ein Kanal, den keine Regel kennt, oder eine Gruppe ohne Regel (messprogramm leer)."""

    messprogramm: str | None
    gruppe: str
    kanal: str | None
    pruefstaende: list[str]
    dateien: int
    kanaele: list[str]  # bei einer Gruppe ohne Regel: ihre Kanäle


class Regeln(BaseModel):
    messprogramme: list[Messprogramm]
    vorschlaege: list[RegelFassung]  # offene, noch nicht freigegeben
    ohne_zuordnung: list[OhneZuordnung]  # in den jüngsten Dateien
    signale: list[SignalAus]
    zuordenbar: list[str]  # Signale, denen eine Regel einen Kanal zuordnen kann
    stammdaten: list[str]  # was eine Regel im Dateikopf finden kann
    umrechnungen: list[Umrechnung]
    klassierungen: list[Klassierung]
