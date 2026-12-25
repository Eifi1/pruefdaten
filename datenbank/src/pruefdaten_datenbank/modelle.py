"""Das Schema als Modell. In die Datenbank kommt es nur über Migrationen.

Zwei Bereiche:

  buch       Buchführung der Messdateien, normalisiert. Hier wird laufend geschrieben
             und geändert: Jede Tatsache steht an genau einer Stelle.
  kennwerte  Sternschema für die Auswertung. Die Fakten zeigen direkt auf flache
             Dimensionen, damit eine Abfrage mit einem Schritt je Dimension auskommt.

Die Fakten zeigen auf künstliche Schlüssel, nie auf Namen. Die Dimensionen werden ohne
Historisierung geführt: Eine geänderte Eigenschaft wird überschrieben.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

BUCH = "buch"
KENNWERTE = "kennwerte"

# Neben jedem Namen steht die Kennung der Person aus dem Anmeldedienst. Sie ändert sich nie und
# ist eindeutig, der Name ist es nicht. Leer bei Diensten und bei Einträgen von früher.
KENNUNG = 255  # so lang darf «sub» in OpenID Connect höchstens sein

STATUS = ("eingegangen", "geprueft", "quarantaene", "abgebrochen")
_STATUS_SQL = ", ".join(f"'{s}'" for s in STATUS)


class Basis(DeclarativeBase):
    # Feste Namen für Schlüssel und Bedingungen, damit Migrationen sie ansprechen können
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def _zeit(**mehr: object) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), **mehr)  # type: ignore[arg-type]


# --- Buchführung -------------------------------------------------------------------------


class Pruefstand(Basis):
    __tablename__ = "pruefstand"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    messprogramm: Mapped[str | None] = mapped_column(String(50))


class Versuch(Basis):
    """Ein Dauerlauf. Auftrag und Projekt lassen sich hier korrigieren, ohne Dateien anzufassen."""

    __tablename__ = "versuch"
    __table_args__ = (UniqueConstraint("pruefstand_id", "name"), {"schema": BUCH})

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pruefstand_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.pruefstand.id"))
    name: Mapped[str] = mapped_column(String(100))
    auftrag: Mapped[str | None] = mapped_column(String(50))
    projekt: Mapped[str | None] = mapped_column(String(50))
    pruefling: Mapped[str | None] = mapped_column(String(50))
    lastzyklen_geplant: Mapped[int | None]  # so lang soll der Dauerlauf werden, aus dem Dateikopf


class Datei(Basis):
    """Eine Messdatei. Der Löschvermerk hält fest, dass es sie gab und seit wann sie fehlt.

    Der Prüfstand steht an der Datei und nicht nur am Versuch, weil eine Datei in der
    Quarantäne noch keinem Versuch zugeordnet ist.
    """

    __tablename__ = "datei"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_SQL})", name="status"),
        CheckConstraint("deleted = (deleted_at IS NOT NULL)", name="loeschvermerk"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(400), unique=True)
    pruefstand_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.pruefstand.id"))
    versuch_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"), index=True)
    lastzyklus: Mapped[int | None]
    startzeit: Mapped[datetime | None] = _zeit()
    status: Mapped[str] = mapped_column(String(20), server_default="eingegangen", index=True)
    quarantaene_grund: Mapped[str | None]
    eingegangen_am: Mapped[datetime] = _zeit(server_default=func.now())
    deleted: Mapped[bool] = mapped_column(server_default=text("false"))
    deleted_at: Mapped[datetime | None] = _zeit()
    # Letzter technischer Fehler beim Verarbeiten. Leer, sobald ein Versuch gelingt.
    fehler: Mapped[str | None]
    fehler_am: Mapped[datetime | None] = _zeit()
    fehlversuche: Mapped[int] = mapped_column(server_default=text("0"))


class Fassung(Basis):
    """Eine Lieferung einer Messdatei. Gültig ist die mit der höchsten Nummer."""

    __tablename__ = "fassung"
    __table_args__ = (
        UniqueConstraint("datei_id", "nummer"),
        UniqueConstraint("datei_id", "speicher_fassung"),
        CheckConstraint("groesse_byte >= 0", name="groesse"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    datei_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.datei.id"))
    nummer: Mapped[int]
    speicher_fassung: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64))
    groesse_byte: Mapped[int] = mapped_column(BigInteger)
    eingegangen_am: Mapped[datetime] = _zeit(server_default=func.now())
    # Der Lauf ist abgebrochen, das Labor hat die Datei trotzdem übergeben lassen
    abgebrochen: Mapped[bool] = mapped_column(server_default=text("false"))
    # Seit dann lag die Datei fertig auf dem Messrechner, sagt der Übergabedienst
    fertig_am: Mapped[datetime | None] = _zeit()
    # Was der Übergabedienst berichtet: Quittung abgeholt, Datei auf dem Messrechner gelöscht
    abgeholt_am: Mapped[datetime | None] = _zeit()
    lokal_geloescht_am: Mapped[datetime | None] = _zeit()
    lokal_geloescht_grund: Mapped[str | None] = mapped_column(String(20))  # frist, platzmangel
    # Dateikopf, Gruppen und Kanäle, wie die Untersuchung sie fand. Damit lässt sich eine neue
    # Regel an der Datei prüfen, ohne sie zu laden.
    aufbau: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class VersuchAenderung(Basis):
    """Eine Berichtigung am Versuch in der Oberfläche: Stammdaten oder Grenzen."""

    __tablename__ = "versuch_aenderung"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    versuch_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"), index=True)
    zeit: Mapped[datetime] = _zeit(server_default=func.now())
    wer: Mapped[str] = mapped_column(String(100))
    wer_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    feld: Mapped[str] = mapped_column(String(80))
    alt: Mapped[str | None]
    neu: Mapped[str | None]


class Grenze(Basis):
    """Eigene Grenzen der Regelgüte für einen Versuch. Ohne gilt das Verzeichnis."""

    __tablename__ = "grenze"
    __table_args__ = {"schema": BUCH}

    versuch_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"), primary_key=True)
    regelkreis: Mapped[str] = mapped_column(String(50), primary_key=True)
    r2_mindestens: Mapped[float]
    abweichung_hoechstens: Mapped[float]  # Anteil der Soll-Amplitude


class Untersuchung(Basis):
    """Ein Lauf der Untersuchung einer Fassung. Ohne Ende läuft er noch.

    ergebnis: geprueft, quarantaene, abgebrochen, ueberholt oder fehler.
    schritt: wo der Lauf anhielt, laden, erkennen, vereinheitlichen, rechnen oder schreiben.
    """

    __tablename__ = "untersuchung"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    datei_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.datei.id"), index=True)
    fassung: Mapped[int]
    version: Mapped[str] = mapped_column(String(30))
    begonnen_am: Mapped[datetime] = _zeit(server_default=func.now())
    geladen_am: Mapped[datetime | None] = _zeit()
    erkannt_am: Mapped[datetime | None] = _zeit()
    vereinheitlicht_am: Mapped[datetime | None] = _zeit()
    gerechnet_am: Mapped[datetime | None] = _zeit()
    beendet_am: Mapped[datetime | None] = _zeit()
    ergebnis: Mapped[str | None] = mapped_column(String(20))
    schritt: Mapped[str | None] = mapped_column(String(20))
    grund: Mapped[str | None]
    # Mit welcher Regel des Messprogramms und welcher Ausnahme des Prüfstands er lief
    regel_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.regel.id"))
    ausnahme_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.regel.id"))


class Regel(Basis):
    """Eine Fassung einer Regel: wie ein Messprogramm erkannt und gelesen wird.

    Ohne Prüfstand die Grundregel des Programms, mit Prüfstand eine Ausnahme dafür.
    stand: vorschlag, freigegeben, abgeloest oder verworfen. Je Programm und Prüfstand ist
    höchstens eine Fassung freigegeben.
    """

    __tablename__ = "regel"
    __table_args__ = (
        CheckConstraint(
            "stand IN ('vorschlag', 'freigegeben', 'abgeloest', 'verworfen')", name="stand"
        ),
        CheckConstraint(
            "(stand IN ('freigegeben', 'abgeloest')) = (freigegeben_am IS NOT NULL)",
            name="freigabe",
        ),
        Index(
            "ux_regel_fassung",
            "messprogramm",
            text("coalesce(pruefstand, '')"),
            "fassung",
            unique=True,
        ),
        # Je Programm und Prüfstand gilt höchstens eine Fassung
        Index(
            "ux_regel_gilt",
            "messprogramm",
            text("coalesce(pruefstand, '')"),
            unique=True,
            postgresql_where=text("stand = 'freigegeben'"),
        ),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    messprogramm: Mapped[str] = mapped_column(String(80))
    pruefstand: Mapped[str | None] = mapped_column(String(40))
    fassung: Mapped[int]
    inhalt: Mapped[dict[str, Any]] = mapped_column(JSONB)
    stand: Mapped[str] = mapped_column(String(20))
    vorgeschlagen_von: Mapped[str] = mapped_column(String(100))
    vorgeschlagen_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    vorgeschlagen_am: Mapped[datetime] = _zeit(server_default=func.now())
    freigegeben_von: Mapped[str | None] = mapped_column(String(100))
    freigegeben_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_rolle: Mapped[str | None] = mapped_column(String(30))
    freigegeben_am: Mapped[datetime | None] = _zeit()
    bemerkung: Mapped[str | None]


class Bericht(Basis):
    """Ein verbuchter Bericht des Übergabedienstes. Jeder wird nur einmal verbucht."""

    __tablename__ = "bericht"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(400), unique=True)
    pruefstand: Mapped[str] = mapped_column(String(50))
    zeit: Mapped[datetime] = _zeit()  # Beginn des Durchlaufs, nach der Uhr des Messrechners
    verbucht_am: Mapped[datetime] = _zeit(server_default=func.now())
    ereignisse: Mapped[int]
    unbekannt: Mapped[int]  # Ereignisse zu einer Fassung, die die Buchführung nicht kennt


class Vergleich(Basis):
    """Ein abgelegter Vergleich mehrerer Dauerläufe. Seine Fassungen sind Prüfberichte."""

    __tablename__ = "vergleich"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    nummer: Mapped[int] = mapped_column(unique=True)  # fortlaufend ohne Lücken: VB-0001
    angelegt_am: Mapped[datetime] = _zeit(server_default=func.now())
    angelegt_von: Mapped[str] = mapped_column(String(100))
    angelegt_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class Vergleichslauf(Basis):
    """Welche Dauerläufe ein Vergleich zeigt, in welcher Reihenfolge."""

    __tablename__ = "vergleichslauf"
    __table_args__ = (UniqueConstraint("vergleich_id", "versuch_id"), {"schema": BUCH})

    vergleich_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.vergleich.id"), primary_key=True)
    stelle: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # 0 ist der Bezug
    versuch_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"))


class Pruefbericht(Basis):
    """Eine Fassung eines Berichts, zu einem Dauerlauf oder zu einem Vergleich: erst Entwurf,
    dann freigegeben.

    Daten, Satzvorlage und PDF liegen im Speicher. grundlage fasst zusammen, worauf der
    Bericht beruht: Weicht sie vom heutigen Stand ab, ist er überholt.
    """

    __tablename__ = "pruefbericht"
    __table_args__ = (
        UniqueConstraint("versuch_id", "nummer"),
        UniqueConstraint("vergleich_id", "nummer"),
        CheckConstraint("num_nonnulls(versuch_id, vergleich_id) = 1", name="wozu"),
        CheckConstraint(
            "(freigegeben_am IS NULL) = (freigegeben_von IS NULL) "
            "AND (freigegeben_am IS NULL) = (sha256 IS NULL)",
            name="freigabe",
        ),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    versuch_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"))
    vergleich_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.vergleich.id"))
    nummer: Mapped[int]
    grundlage: Mapped[str] = mapped_column(String(64))
    vorlage: Mapped[str] = mapped_column(String(20))  # Version der Satzvorlage
    erstellt_am: Mapped[datetime] = _zeit(server_default=func.now())
    erstellt_von: Mapped[str] = mapped_column(String(100))
    erstellt_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_am: Mapped[datetime | None] = _zeit()
    freigegeben_von: Mapped[str | None] = mapped_column(String(100))
    freigegeben_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_rolle: Mapped[str | None] = mapped_column(String(30))
    bemerkung: Mapped[str | None]
    sha256: Mapped[str | None] = mapped_column(String(64))  # des freigegebenen PDF


class Weitergabe(Basis):
    """Welche freigegebene Fassung ein Kunde bekommen hat, oder dass er sie nicht braucht.

    Einträge kommen nur dazu. Was für einen Kunden gilt, sagt der zur jüngsten Fassung.
    """

    __tablename__ = "weitergabe"
    __table_args__ = (
        CheckConstraint("art IN ('weitergegeben', 'nicht_noetig')", name="art"),
        # Wer eine Fassung nicht weitergibt, sagt warum
        CheckConstraint("art = 'weitergegeben' OR bemerkung IS NOT NULL", name="grund"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pruefbericht_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.pruefbericht.id"), index=True)
    empfaenger: Mapped[str] = mapped_column(String(200))
    art: Mapped[str] = mapped_column(String(20))
    am: Mapped[date] = mapped_column(Date)
    bemerkung: Mapped[str | None]
    erfasst_am: Mapped[datetime] = _zeit(server_default=func.now())
    erfasst_von: Mapped[str] = mapped_column(String(100))
    erfasst_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class Ereignis(Basis):
    """Jede Statusänderung einer Datei, damit Löschungen und Quarantäne nachvollziehbar sind."""

    __tablename__ = "ereignis"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    datei_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.datei.id"), index=True)
    zeit: Mapped[datetime] = _zeit(server_default=func.now())
    status_alt: Mapped[str | None] = mapped_column(String(20))
    status_neu: Mapped[str] = mapped_column(String(20))
    grund: Mapped[str | None]
    wer: Mapped[str | None] = mapped_column(String(100))
    wer_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class Abgleichslauf(Basis):
    """Ein Lauf des Abgleichs zwischen Speicher und Buchführung, auch wenn er nichts fand."""

    __tablename__ = "abgleich"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    zeit: Mapped[datetime] = _zeit(server_default=func.now(), index=True)
    wer: Mapped[str] = mapped_column(String(100))
    wer_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    vorsatz: Mapped[str] = mapped_column(String(400))
    nachverbucht: Mapped[int]
    nachquittiert: Mapped[int]
    fehlt_im_speicher: Mapped[int]
    wieder_da: Mapped[int]
    # Gelöschte alte Fassungen von Lebenszeichen (nur die jüngste zählt)
    alte_lebenszeichen: Mapped[int] = mapped_column(server_default="0")
    schluessel: Mapped[dict[str, list[str]]] = mapped_column(JSONB)  # die betroffenen Dateien


# --- Kennwerte: Dimensionen --------------------------------------------------------------


class DimDatum(Basis):
    __tablename__ = "dim_datum"
    __table_args__ = {"schema": KENNWERTE}

    datum_key: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # 20260304
    datum: Mapped[date] = mapped_column(Date, unique=True)
    jahr: Mapped[int]
    quartal: Mapped[int]
    monat: Mapped[int]
    kalenderwoche: Mapped[int]
    kw_jahr: Mapped[int]  # das Jahr, zu dem die Kalenderwoche gehört
    wochentag: Mapped[int]  # 1 = Montag


class DimPruefstand(Basis):
    __tablename__ = "dim_pruefstand"
    __table_args__ = {"schema": KENNWERTE}

    pruefstand_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    buch_id: Mapped[int] = mapped_column(BigInteger, unique=True)  # buch.pruefstand.id
    name: Mapped[str] = mapped_column(String(50))
    messprogramm: Mapped[str | None] = mapped_column(String(50))


class DimVersuch(Basis):
    __tablename__ = "dim_versuch"
    __table_args__ = {"schema": KENNWERTE}

    versuch_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    buch_id: Mapped[int] = mapped_column(BigInteger, unique=True)  # buch.versuch.id
    name: Mapped[str] = mapped_column(String(100))
    auftrag: Mapped[str | None] = mapped_column(String(50))
    projekt: Mapped[str | None] = mapped_column(String(50))
    pruefling: Mapped[str | None] = mapped_column(String(50))


class DimMessdatei(Basis):
    """Eine Messdatei ist ein Lastzyklus."""

    __tablename__ = "dim_messdatei"
    __table_args__ = {"schema": KENNWERTE}

    messdatei_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    buch_id: Mapped[int] = mapped_column(BigInteger, unique=True)  # buch.datei.id
    schluessel: Mapped[str] = mapped_column(String(400))
    lastzyklus: Mapped[int | None]
    startzeit: Mapped[datetime | None] = _zeit()
    gueltige_fassung: Mapped[int]


class DimKanal(Basis):
    """Je Messgrösse gilt eine Einheit. Beim Schreiben der Kennwerte wird umgerechnet."""

    __tablename__ = "dim_kanal"
    __table_args__ = (
        CheckConstraint("rolle IN ('soll', 'ist')", name="rolle"),
        CheckConstraint("art IN ('gemessen', 'berechnet')", name="art"),
        {"schema": KENNWERTE},
    )

    kanal_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    signal: Mapped[str] = mapped_column(String(50), unique=True)  # z. B. kraft_ist
    messgroesse: Mapped[str] = mapped_column(String(50))
    einheit: Mapped[str] = mapped_column(String(20))
    rolle: Mapped[str | None] = mapped_column(String(10))
    art: Mapped[str] = mapped_column(String(10), server_default="gemessen")


class DimKennwertart(Basis):
    """Das Verzeichnis der Kennwerte in der schmalen Tabelle.

    einheit leer bedeutet: Der Kennwert hat die Einheit seines Kanals.
    """

    __tablename__ = "dim_kennwertart"
    __table_args__ = {"schema": KENNWERTE}

    kennwertart_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    beschreibung: Mapped[str | None]
    einheit: Mapped[str | None] = mapped_column(String(20))


class DimRegelkreis(Basis):
    __tablename__ = "dim_regelkreis"
    __table_args__ = {"schema": KENNWERTE}

    regelkreis_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    soll_signal: Mapped[str] = mapped_column(String(50))
    ist_signal: Mapped[str] = mapped_column(String(50))
    einheit: Mapped[str] = mapped_column(String(20))


class DimKlasse(Basis):
    """Klassen einer Messgrösse für das Kollektiv.

    Die Grenzen sind fest. Neue Grenzen sind eine neue Fassung mit neuen Zeilen, sonst
    liessen sich Kollektive nicht addieren.
    """

    __tablename__ = "dim_klasse"
    __table_args__ = (
        UniqueConstraint("messgroesse", "grenzen_fassung", "nummer"),
        CheckConstraint("obergrenze > untergrenze", name="grenzen"),
        {"schema": KENNWERTE},
    )

    klasse_key: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    messgroesse: Mapped[str] = mapped_column(String(50))
    grenzen_fassung: Mapped[int]
    nummer: Mapped[int]
    untergrenze: Mapped[float]
    obergrenze: Mapped[float]
    einheit: Mapped[str] = mapped_column(String(20))


class Rechenvorschrift(Basis):
    """Die Versionen der Fachlogik. Das Labor sieht nur Kennwerte freigegebener Versionen."""

    __tablename__ = "rechenvorschrift"
    __table_args__ = {"schema": KENNWERTE}

    version: Mapped[str] = mapped_column(String(30), primary_key=True)
    freigegeben_am: Mapped[datetime | None] = _zeit()
    freigegeben_von: Mapped[str | None] = mapped_column(String(100))
    freigegeben_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_rolle: Mapped[str | None] = mapped_column(String(30))
    bemerkung: Mapped[str | None]
    # Wie die Version rechnet, abgelegt beim ersten Rechnen und danach nie mehr geändert
    quelltext: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    stellen: Mapped[list[dict[str, str | int]] | None] = mapped_column(JSONB)
    quelltext_am: Mapped[datetime | None] = _zeit()
    rechnungen: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)  # Name, Kennung, Signale


# --- Kennwerte: Fakten -------------------------------------------------------------------
# Getrennt nach Körnung, nicht nach Kennwertart. Jede Zeile trägt die Fassung der Messdatei
# und die Version der Rechenvorschrift: Neu gerechnete Werte kommen dazu, alte bleiben.


def _dim(tabelle: str, schluessel: str, *, teil_des_schluessels: bool = False) -> Mapped[int]:
    return mapped_column(
        ForeignKey(f"{KENNWERTE}.{tabelle}.{schluessel}"), primary_key=teil_des_schluessels
    )


def _fassung() -> Mapped[int]:
    return mapped_column(primary_key=True)


def _version() -> Mapped[str]:
    return mapped_column(ForeignKey(f"{KENNWERTE}.rechenvorschrift.version"), primary_key=True)


class FaktKennwertKanal(Basis):
    """Breit: eine Zeile je Messdatei und Kanal mit den Kennwerten, die jeder Kanal hat."""

    __tablename__ = "fakt_kennwert_kanal"
    __table_args__ = (Index(None, "versuch_key"), {"schema": KENNWERTE})

    messdatei_key: Mapped[int] = _dim("dim_messdatei", "messdatei_key", teil_des_schluessels=True)
    kanal_key: Mapped[int] = _dim("dim_kanal", "kanal_key", teil_des_schluessels=True)
    fassung: Mapped[int] = _fassung()
    version: Mapped[str] = _version()
    pruefstand_key: Mapped[int] = _dim("dim_pruefstand", "pruefstand_key")
    versuch_key: Mapped[int] = _dim("dim_versuch", "versuch_key")
    datum_key: Mapped[int] = _dim("dim_datum", "datum_key")
    minimum: Mapped[float]
    maximum: Mapped[float]
    mittelwert: Mapped[float]
    anzahl_werte: Mapped[int] = mapped_column(BigInteger)
    berechnet_am: Mapped[datetime] = _zeit(server_default=func.now())


class FaktKennwertZusatz(Basis):
    """Schmal: eine Zeile je Messdatei, Kanal und Kennwertart, für neue und besondere Kennwerte."""

    __tablename__ = "fakt_kennwert_zusatz"
    __table_args__ = (Index(None, "versuch_key"), {"schema": KENNWERTE})

    messdatei_key: Mapped[int] = _dim("dim_messdatei", "messdatei_key", teil_des_schluessels=True)
    kanal_key: Mapped[int] = _dim("dim_kanal", "kanal_key", teil_des_schluessels=True)
    kennwertart_key: Mapped[int] = _dim(
        "dim_kennwertart", "kennwertart_key", teil_des_schluessels=True
    )
    fassung: Mapped[int] = _fassung()
    version: Mapped[str] = _version()
    pruefstand_key: Mapped[int] = _dim("dim_pruefstand", "pruefstand_key")
    versuch_key: Mapped[int] = _dim("dim_versuch", "versuch_key")
    datum_key: Mapped[int] = _dim("dim_datum", "datum_key")
    wert: Mapped[float]
    berechnet_am: Mapped[datetime] = _zeit(server_default=func.now())


class FaktKennwertDatei(Basis):
    """Eine Zeile je Messdatei mit Kennwerten aus mehreren Kanälen."""

    __tablename__ = "fakt_kennwert_datei"
    __table_args__ = (Index(None, "versuch_key"), {"schema": KENNWERTE})

    messdatei_key: Mapped[int] = _dim("dim_messdatei", "messdatei_key", teil_des_schluessels=True)
    fassung: Mapped[int] = _fassung()
    version: Mapped[str] = _version()
    pruefstand_key: Mapped[int] = _dim("dim_pruefstand", "pruefstand_key")
    versuch_key: Mapped[int] = _dim("dim_versuch", "versuch_key")
    datum_key: Mapped[int] = _dim("dim_datum", "datum_key")
    dauer_s: Mapped[float]
    abtastrate_hz: Mapped[float]
    anzahl_schwingspiele: Mapped[int | None]
    steifigkeit_n_je_mm: Mapped[float | None]
    arbeit_j: Mapped[float | None]  # aus Kraft und Geschwindigkeit, leer ohne Geschwindigkeit
    berechnet_am: Mapped[datetime] = _zeit(server_default=func.now())


class FaktRegelguete(Basis):
    """Breit: eine Zeile je Messdatei und Regelkreis."""

    __tablename__ = "fakt_regelguete"
    __table_args__ = (Index(None, "versuch_key"), {"schema": KENNWERTE})

    messdatei_key: Mapped[int] = _dim("dim_messdatei", "messdatei_key", teil_des_schluessels=True)
    regelkreis_key: Mapped[int] = _dim(
        "dim_regelkreis", "regelkreis_key", teil_des_schluessels=True
    )
    fassung: Mapped[int] = _fassung()
    version: Mapped[str] = _version()
    pruefstand_key: Mapped[int] = _dim("dim_pruefstand", "pruefstand_key")
    versuch_key: Mapped[int] = _dim("dim_versuch", "versuch_key")
    datum_key: Mapped[int] = _dim("dim_datum", "datum_key")
    mae: Mapped[float]  # mittlere absolute Abweichung
    rmse: Mapped[float]  # Wurzel der mittleren quadratischen Abweichung
    groesste_abweichung: Mapped[float]
    r2: Mapped[float | None]  # leer bei konstantem Sollwert
    anzahl_werte: Mapped[int] = mapped_column(BigInteger)
    berechnet_am: Mapped[datetime] = _zeit(server_default=func.now())


class FaktKollektiv(Basis):
    """Anzahl Schwingspiele je Messdatei, Kanal, Klasse von und Klasse nach.

    Ein Schwingspiel läuft von einem Wert zu einem anderen und zurück. Additiv: Die
    Kollektive der Lastzyklen eines Dauerlaufs lassen sich zusammenzählen.
    """

    __tablename__ = "fakt_kollektiv"
    __table_args__ = (Index(None, "versuch_key"), {"schema": KENNWERTE})

    messdatei_key: Mapped[int] = _dim("dim_messdatei", "messdatei_key", teil_des_schluessels=True)
    kanal_key: Mapped[int] = _dim("dim_kanal", "kanal_key", teil_des_schluessels=True)
    klasse_von_key: Mapped[int] = _dim("dim_klasse", "klasse_key", teil_des_schluessels=True)
    klasse_nach_key: Mapped[int] = _dim("dim_klasse", "klasse_key", teil_des_schluessels=True)
    fassung: Mapped[int] = _fassung()
    version: Mapped[str] = _version()
    pruefstand_key: Mapped[int] = _dim("dim_pruefstand", "pruefstand_key")
    versuch_key: Mapped[int] = _dim("dim_versuch", "versuch_key")
    datum_key: Mapped[int] = _dim("dim_datum", "datum_key")
    anzahl_schwingspiele: Mapped[int] = mapped_column(BigInteger)
    berechnet_am: Mapped[datetime] = _zeit(server_default=func.now())
