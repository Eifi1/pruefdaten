"""Was die Schnittstelle antwortet. Aus diesen Modellen entstehen die Typen der Oberfläche."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Ich(BaseModel):
    name: str
    rollen: list[str]


# --- Dateien -----------------------------------------------------------------------------


class Dateizeile(BaseModel):
    id: int
    schluessel: str
    name: str
    pruefstand: str
    versuch_id: int | None
    versuch: str | None
    lastzyklus: int | None
    startzeit: datetime | None
    status: str
    quarantaene_grund: str | None
    fehler: str | None
    geloescht: bool
    eingegangen_am: datetime
    fassungen: int
    groesse_byte: int  # der gültigen Fassung


class Dateiliste(BaseModel):
    gesamt: int
    zeilen: list[Dateizeile]


class FassungAus(BaseModel):
    nummer: int
    sha256: str
    groesse_byte: int
    eingegangen_am: datetime
    speicher_fassung: str
    gueltig: bool
    quittiert: bool  # die Quittung für den Messrechner liegt im Speicher
    vorschau: bool
    versionen: list[str]  # Rechenvorschriften, mit denen diese Fassung gerechnet ist


class EreignisAus(BaseModel):
    zeit: datetime
    status_alt: str | None
    status_neu: str
    grund: str | None
    wer: str | None


class VersuchKurz(BaseModel):
    id: int
    name: str
    auftrag: str | None
    projekt: str | None
    pruefling: str | None


class Dateidetail(Dateizeile):
    messprogramm: str | None
    fehler_am: datetime | None
    fehlversuche: int
    geloescht_am: datetime | None
    versuch_daten: VersuchKurz | None
    fassungen_liste: list[FassungAus]
    ereignisse: list[EreignisAus]


# --- Kennwerte ---------------------------------------------------------------------------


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


# --- Versuche ----------------------------------------------------------------------------


class VersuchZeile(VersuchKurz):
    pruefstand: str
    messprogramm: str | None
    dateien: int
    geprueft: int
    quarantaene: int
    erster_start: datetime | None
    letzter_start: datetime | None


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


# --- Rechenvorschriften ------------------------------------------------------------------


class Rechenvorschrift(BaseModel):
    version: str
    installiert: bool
    freigegeben_am: datetime | None
    freigegeben_von: str | None
    bemerkung: str | None
    dateien: int  # Messdateien, deren gültige Fassung mit dieser Version gerechnet ist


class Rechenvorschriften(BaseModel):
    installiert: str
    geprueft: int  # Messdateien mit Status «geprüft»
    nicht_nachgerechnet: int  # davon ohne Kennwerte der installierten Version
    versionen: list[Rechenvorschrift]


class Freigabe(BaseModel):
    bemerkung: str | None = None


# --- Stand -------------------------------------------------------------------------------


class Messrechner(BaseModel):
    pruefstand: str
    letzter_kontakt: datetime | None
    wartet_auf_quittung: int | None


class LiegenGeblieben(BaseModel):
    pruefstand: str
    datei: str
    groesse_byte: int
    letzte_aenderung: datetime
    gemeldet_am: datetime
    # Der Entscheid des Labors, solange der Messrechner ihn noch nicht ausgeführt hat
    entscheid: str | None = None
    entschieden_von: str | None = None
    entschieden_am: datetime | None = None


class Entscheid(BaseModel):
    pruefstand: str
    datei: str
    entscheid: Literal["uebergeben", "verwerfen"]


class Meldung(BaseModel):
    """Etwas, wo jemand hinsehen muss. Abgeleitet aus dem Stand, nicht eigens gespeichert."""

    art: str
    zustaendig: str  # die Rolle, an die die Meldung geht
    text: str
    verweis: str  # Seite der Oberfläche, auf der sich die Sache klären lässt
    seit: datetime | None


class Ueberwachung(BaseModel):
    """Die Grössen für die Überwachung der IT, je eine Zahl."""

    zeit: datetime
    messrechner: int
    messrechner_ohne_kontakt: int  # länger als eine Stunde kein Lebenszeichen
    aeltester_kontakt_s: float | None
    rueckstau: int
    quarantaene: int
    fehlgeschlagen: int
    liegen_geblieben: int
    fehlt_im_speicher: int
    belegt_byte: int
    letzter_abgleich_s: float | None  # so lange ist der letzte Abgleich her
    installierte_version_freigegeben: bool


class Fehlgeschlagen(BaseModel):
    datei_id: int
    schluessel: str
    fehler: str
    fehler_am: datetime | None
    fehlversuche: int


class AbgleichAus(BaseModel):
    id: int
    zeit: datetime
    wer: str
    nachverbucht: int
    nachquittiert: int
    fehlt_im_speicher: int
    wieder_da: int
    schluessel: dict[str, list[str]]


class Stand(BaseModel):
    zeit: datetime
    dateien: dict[str, int]  # je Status
    mit_loeschvermerk: int
    rueckstau: int  # eingegangen und ohne vermerkten Fehler
    fehlgeschlagen: list[Fehlgeschlagen]
    messrechner: list[Messrechner]
    liegen_geblieben: list[LiegenGeblieben]
    meldungen: list[Meldung]
    letzter_abgleich: AbgleichAus | None
    belegt_byte: int  # alle Fassungen aller Messdateien
    installierte_version: str
    version_freigegeben: bool
    nicht_nachgerechnet: int


# --- Regeln ------------------------------------------------------------------------------


class Zuordnung(BaseModel):
    kanal: str
    signal: str
    pflicht: bool


class Messprogramm(BaseModel):
    name: str
    gruppe: str
    einheit_steht_in: str | None
    kanaele: list[Zuordnung]
    stammdaten: dict[str, str]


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


class Regeln(BaseModel):
    messprogramme: list[Messprogramm]
    signale: list[SignalAus]
    umrechnungen: list[Umrechnung]
    klassierungen: list[Klassierung]


class PruefstandAus(BaseModel):
    id: int
    name: str
    messprogramm: str | None
    dateien: int
