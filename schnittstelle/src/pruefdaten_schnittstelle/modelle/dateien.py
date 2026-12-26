"""Messdateien, ihre Fassungen und ihr Weg."""

from datetime import datetime

from pydantic import BaseModel, Field

from pruefdaten_datenbank.werte import Ergebnis, Schritt, Status


class UntersuchungAus(BaseModel):
    """Ein Lauf der Untersuchung. Ohne Ende läuft er noch."""

    fassung: int
    version: str
    begonnen_am: datetime
    geladen_am: datetime | None
    erkannt_am: datetime | None
    vereinheitlicht_am: datetime | None
    gerechnet_am: datetime | None
    beendet_am: datetime | None
    ergebnis: Ergebnis | None
    schritt: Schritt | None  # wo er anhielt
    grund: str | None


class Weg(BaseModel):
    """Woraus die Oberfläche den Weg der gültigen Fassung zeichnet. Leer, was noch nicht war."""

    fertig_am: datetime | None  # seit dann lag die Datei fertig auf dem Messrechner
    quittiert_am: datetime | None  # seit dann liegt die Quittung für den Messrechner bereit
    untersuchung: UntersuchungAus | None  # der jüngste Lauf für die gültige Fassung
    gerechnet_am: datetime | None  # die jüngste Rechnung
    gerechnet_mit: str | None  # Version der Rechenvorschrift
    sichtbar_seit: datetime | None  # seit dann sieht das Labor Kennwerte dieser Datei
    freigegeben_mit: str | None
    freigegeben_von: str | None
    # Was der Übergabedienst berichtet hat
    abgeholt_am: datetime | None
    lokal_geloescht_am: datetime | None
    lokal_geloescht_grund: str | None  # frist oder platzmangel, leer wenn unbekannt
    # Aus dem jüngsten Lebenszeichen des Messrechners
    letzter_kontakt: datetime | None
    aufbewahrung_tage: float | None  # so lange bleibt eine abgeholte Datei lokal


class Dateizeile(BaseModel):
    id: int
    schluessel: str
    name: str
    pruefstand: str
    versuch_id: int | None
    versuch: str | None
    lastzyklus: int | None
    startzeit: datetime | None
    status: Status
    quarantaene_grund: str | None
    fehler: str | None
    geloescht: bool
    eingegangen_am: datetime
    fassungen: int
    groesse_byte: int  # der gültigen Fassung
    weg: Weg


class Dateiliste(BaseModel):
    gesamt: int
    zeilen: list[Dateizeile]


class FassungAus(BaseModel):
    nummer: int
    sha256: str
    groesse_byte: int
    eingegangen_am: datetime
    fertig_am: datetime | None  # seit dann lag sie fertig auf dem Messrechner
    hochgeladen_am: datetime | None  # wann der Speicher sie bekam
    speicher_fassung: str
    gueltig: bool
    quittiert: bool  # die Quittung für den Messrechner liegt im Speicher
    abgeholt_am: datetime | None  # hat der Messrechner berichtet
    lokal_geloescht_am: datetime | None
    vorschau: bool
    versionen: list[str]  # Rechenvorschriften, mit denen diese Fassung gerechnet ist


class EreignisAus(BaseModel):
    zeit: datetime
    status_alt: Status | None
    status_neu: Status
    grund: str | None
    wer: str | None


class VersuchKurz(BaseModel):
    id: int
    name: str
    auftrag: str | None
    projekt: str | None
    pruefling: str | None
    lastzyklen_geplant: int | None


class Stammdaten(BaseModel):
    """Was sich an einem Versuch berichtigen lässt. Nur genannte Felder ändern sich."""

    auftrag: str | None = Field(None, max_length=50)
    projekt: str | None = Field(None, max_length=50)
    pruefling: str | None = Field(None, max_length=50)
    lastzyklen_geplant: int | None = Field(None, ge=1, le=1_000_000)


class AenderungAus(BaseModel):
    zeit: datetime
    wer: str
    feld: str
    alt: str | None
    neu: str | None


class GrenzeEin(BaseModel):
    r2_mindestens: float = Field(ge=0, le=1)
    abweichung_hoechstens: float = Field(gt=0, le=1)  # Anteil der Soll-Amplitude


class Dateidetail(Dateizeile):
    messprogramm: str | None
    fehler_am: datetime | None
    fehlversuche: int
    geloescht_am: datetime | None
    versuch_daten: VersuchKurz | None
    zurueckholbar: bool  # fehlt im Speicher, aber die Fassungen liegen noch unter einem Vermerk
    fassungen_liste: list[FassungAus]
    ereignisse: list[EreignisAus]
    untersuchungen: list[UntersuchungAus]  # alle Läufe, der älteste zuerst


class Angestossen(BaseModel):
    dateien: list[int]  # die neu angestossenen Dateien


class Huellkurve(BaseModel):
    einheit: str
    minimum: list[float]  # je Abschnitt
    maximum: list[float]


class Messvorschau(BaseModel):
    """Die Vorschau einer Messdatei, wie die Auswertung sie im Speicher abgelegt hat."""

    format: int
    abtastrate_hz: float
    abschnitt_s: float  # Abschnitt i beginnt bei i * abschnitt_s
    kanaele: dict[str, Huellkurve]
