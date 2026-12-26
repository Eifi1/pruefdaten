"""Der Stand der Plattform."""

from datetime import datetime

from pydantic import BaseModel

from pruefdaten_datenbank.werte import Status
from pruefdaten_plattform.betrieb.meldungen import Meldung
from pruefdaten_plattform.betrieb.messrechner import Entscheidung, LiegenGeblieben, Messrechner
from pruefdaten_plattform.betrieb.profillauf import Grenze, Profillauf


class Entscheid(BaseModel):
    """Gilt für die Datei, wie die Meldung sie beschrieb. Schreibt das Messprogramm danach
    weiter oder legt es unter demselben Namen eine neue an, gilt er für sie nicht."""

    pruefstand: str
    datei: str
    letzte_aenderung: datetime  # aus der Meldung, über die entschieden wird
    entscheid: Entscheidung


class Offen(BaseModel):
    """Wie viele Dateien auf jemanden warten, für die Zahl in der Navigation."""

    quarantaene: int
    fehlgeschlagen: int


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
    alte_lebenszeichen: int  # gelöschte alte Fassungen von Lebenszeichen
    schluessel: dict[str, list[str]]


class Aenderung(BaseModel):
    """Eine Änderung der Buchführung, gemeldet über /api/aenderungen."""

    tabelle: str


class Profillaeufe(BaseModel):
    grenzen: list[Grenze]
    laeufe: list[Profillauf]


class StandWeg(BaseModel):
    """Wie viele Messdateien an jeder Station des Wegs angekommen sind. Ohne Löschvermerk,
    soweit nicht anders gesagt; je Datei zählt die gültige Fassung."""

    im_speicher: int
    mehrere_fassungen: int  # mit Nachlieferung
    quittiert: int  # die Quittung liegt im Speicher
    erkannt: int  # einem Versuch zugeordnet
    messprogramme: int  # so viele verschiedene sind erkannt
    gerechnet: int  # mit Kennwerten
    in_untersuchung: int  # gerade jetzt
    sichtbar: int  # Kennwerte einer freigegebenen Version
    freigegeben_seit: datetime | None  # die installierte Version
    abgeholt: int  # Quittung abgeholt, sagt der Messrechner
    lokal_geloescht: int


class Stand(BaseModel):
    zeit: datetime
    dateien: dict[Status, int]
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
    weg: StandWeg
    profillaeufe: list[Profillauf]  # die laufen oder stocken


class PruefstandAus(BaseModel):
    id: int
    name: str
    messprogramm: str | None
    dateien: int
