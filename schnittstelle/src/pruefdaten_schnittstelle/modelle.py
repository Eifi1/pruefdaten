"""Was die Schnittstelle antwortet. Aus diesen Modellen entstehen die Typen der Oberfläche."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class LokalePerson(BaseModel):
    name: str
    rollen: list[str]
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
    rolle: str | None  # welche Rolle sie hier gibt


class Ich(BaseModel):
    name: str
    kennung: str  # eindeutig und unveränderlich, steht neben jeder Handlung
    rollen: list[str]
    gruppen: list[Gruppe]
    gilt_bis: datetime | None
    aussteller: str | None  # der Anmeldedienst, None in der lokalen Entwicklung


class Handlung(BaseModel):
    zeit: datetime
    was: str
    verweis: str
    name: str  # wie die Person damals hiess
    rolle: str | None  # bei Freigaben: mit welcher Rolle


# --- Dateien -----------------------------------------------------------------------------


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
    ergebnis: str | None  # geprueft, quarantaene, abgebrochen, ueberholt, fehler
    schritt: str | None  # wo er anhielt: laden, erkennen, vereinheitlichen, rechnen, schreiben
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
    status: str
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


# --- Rechenvorschriften ------------------------------------------------------------------


class Rechenvorschrift(BaseModel):
    version: str
    installiert: bool
    freigegeben_am: datetime | None
    freigegeben_von: str | None
    bemerkung: str | None
    dateien: int  # Messdateien, deren gültige Fassung mit dieser Version gerechnet ist
    quelltext: bool  # Ihr Quelltext lässt sich ansehen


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


class Rechenvorschriften(BaseModel):
    installiert: str
    geprueft: int  # Messdateien mit Status «geprüft»
    nicht_nachgerechnet: int  # davon ohne Kennwerte der installierten Version
    versionen: list[Rechenvorschrift]


class Angestossen(BaseModel):
    dateien: list[int]  # die neu angestossenen Dateien


class Freigabe(BaseModel):
    bemerkung: str | None = None


# --- Stand -------------------------------------------------------------------------------


class Wartend(BaseModel):
    """Eine fertige Datei, die der Übergabedienst nicht hochladen konnte."""

    datei: str
    fertig_seit: datetime
    groesse_byte: int
    fehler: str


class LaufendeRegelguete(BaseModel):
    """Die Regelgüte über alles bisher Geschriebene, vom Übergabedienst mitgelesen."""

    regelkreis: str
    r2: float | None
    abweichung_anteil: float | None
    werte: int


class Laufend(BaseModel):
    """Eine vorläufige Datei, die das Messprogramm gerade schreibt."""

    datei: str
    groesse_byte: int
    geaendert: datetime
    regelguete: list[LaufendeRegelguete] = []  # leer ohne Vorgabe der Plattform


class Messrechner(BaseModel):
    pruefstand: str
    # Aus dem jüngsten Lebenszeichen, leer ohne eines
    letzter_kontakt: datetime | None
    laufend: list[Laufend]
    wartet_auf_hochladen: int | None
    wartend: list[Wartend]  # die ältesten, höchstens 20
    wartet_auf_quittung: int | None
    lokal_vorhanden: int | None  # übergeben und noch auf dem Messrechner
    freier_platz_byte: int | None
    aufbewahrung_tage: float | None
    # Aus der Buchführung: gültige Fassungen, die der Messrechner gelöscht hat
    lokal_geloescht: int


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
    alte_lebenszeichen: int  # gelöschte alte Fassungen von Lebenszeichen
    schluessel: dict[str, list[str]]


class Aenderung(BaseModel):
    """Eine Änderung der Buchführung, gemeldet über /api/aenderungen."""

    tabelle: str


# --- Profillaufüberwachung -----------------------------------------------------------------


class Grenze(BaseModel):
    regelkreis: str
    r2_mindestens: float
    abweichung_hoechstens: float  # Anteil der Soll-Amplitude
    eigen: bool = False  # für diesen Versuch gesetzt, sonst die übliche aus dem Verzeichnis


class Ueberschreitung(BaseModel):
    """Ein Lastzyklus, dessen Regelgüte eine Grenze verletzt."""

    datei_id: int
    lastzyklus: int | None
    regelkreis: str
    r2: float | None
    abweichung_anteil: float | None  # grösste Abweichung durch Soll-Amplitude
    text: str


class LaufenderLastzyklus(Laufend):
    anteil: float | None  # geschätzt aus der Grösse der fertigen Lastzyklen
    verletzt: str | None  # was an der Regelgüte bis jetzt eine Grenze reisst


class Profillauf(BaseModel):
    """Wie ein Dauerlauf steht: läuft, stockt, beendet oder ruht."""

    versuch_id: int
    versuch: str
    pruefstand: str
    zustand: Literal["laeuft", "stockt", "beendet", "ruht"]
    seit: datetime | None  # letztes Lebenszeichen des Laufs: Start oder Schreiben
    lastzyklen: int  # angekommen
    letzter_lastzyklus: int | None
    lastzyklen_geplant: int | None
    erster_start: datetime | None
    letzter_start: datetime | None
    takt_s: float | None  # üblicher Abstand zweier Lastzyklen
    voraussichtliches_ende: datetime | None
    laufend: LaufenderLastzyklus | None
    ueberschreitungen: int
    juengste_ueberschreitungen: list[Ueberschreitung]  # die jüngsten zuerst, höchstens 20
    grenzen: list[Grenze]  # die für diesen Versuch gelten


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
    weg: StandWeg
    profillaeufe: list[Profillauf]  # die laufen oder stocken


# --- Regeln ------------------------------------------------------------------------------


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


class PruefstandAus(BaseModel):
    id: int
    name: str
    messprogramm: str | None
    dateien: int
