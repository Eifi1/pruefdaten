"""Die Buchführung der Messdateien, normalisiert."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pruefdaten_datenbank.modelle.basis import BUCH, KENNUNG, Basis, zeitspalte
from pruefdaten_datenbank.werte import (
    Ergebnis,
    Regelstand,
    Schritt,
    Status,
    Weitergabeart,
    bedingung,
)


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
        CheckConstraint(bedingung("status", Status), name="status"),
        CheckConstraint("deleted = (deleted_at IS NOT NULL)", name="loeschvermerk"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(400), unique=True)
    pruefstand_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.pruefstand.id"))
    versuch_id: Mapped[int | None] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"), index=True)
    lastzyklus: Mapped[int | None]
    startzeit: Mapped[datetime | None] = zeitspalte()
    status: Mapped[Status] = mapped_column(String(20), server_default="eingegangen", index=True)
    quarantaene_grund: Mapped[str | None]
    eingegangen_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    deleted: Mapped[bool] = mapped_column(server_default=text("false"))
    deleted_at: Mapped[datetime | None] = zeitspalte()
    # Letzter technischer Fehler beim Verarbeiten. Leer, sobald ein Versuch gelingt.
    fehler: Mapped[str | None]
    fehler_am: Mapped[datetime | None] = zeitspalte()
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
    eingegangen_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    # Der Lauf ist abgebrochen, das Labor hat die Datei trotzdem übergeben lassen
    abgebrochen: Mapped[bool] = mapped_column(server_default=text("false"))
    # Seit dann lag die Datei fertig auf dem Messrechner, sagt der Übergabedienst
    fertig_am: Mapped[datetime | None] = zeitspalte()
    # Was der Übergabedienst berichtet: Quittung abgeholt, Datei auf dem Messrechner gelöscht
    abgeholt_am: Mapped[datetime | None] = zeitspalte()
    lokal_geloescht_am: Mapped[datetime | None] = zeitspalte()
    lokal_geloescht_grund: Mapped[str | None] = mapped_column(String(20))  # frist, platzmangel
    # Dateikopf, Gruppen und Kanäle, wie die Untersuchung sie fand. Damit lässt sich eine neue
    # Regel an der Datei prüfen, ohne sie zu laden.
    aufbau: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Seit dann liegt die Quittung im Speicher. Dort gilt sie, hier steht sie zum Zählen:
    # Der Abgleich trägt nach, was nicht zusammenpasst.
    quittiert_am: Mapped[datetime | None] = zeitspalte()


class VersuchAenderung(Basis):
    """Eine Berichtigung am Versuch in der Oberfläche: Stammdaten oder Grenzen."""

    __tablename__ = "versuch_aenderung"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    versuch_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.versuch.id"), index=True)
    zeit: Mapped[datetime] = zeitspalte(server_default=func.now())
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
    __table_args__ = (
        CheckConstraint(bedingung("ergebnis", Ergebnis), name="ergebnis"),
        CheckConstraint(bedingung("schritt", Schritt), name="schritt"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    datei_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.datei.id"), index=True)
    fassung: Mapped[int]
    version: Mapped[str] = mapped_column(String(30))
    begonnen_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    geladen_am: Mapped[datetime | None] = zeitspalte()
    erkannt_am: Mapped[datetime | None] = zeitspalte()
    vereinheitlicht_am: Mapped[datetime | None] = zeitspalte()
    gerechnet_am: Mapped[datetime | None] = zeitspalte()
    beendet_am: Mapped[datetime | None] = zeitspalte()
    ergebnis: Mapped[Ergebnis | None] = mapped_column(String(20))
    schritt: Mapped[Schritt | None] = mapped_column(String(20))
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
        CheckConstraint(bedingung("stand", Regelstand), name="stand"),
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
    stand: Mapped[Regelstand] = mapped_column(String(20))
    vorgeschlagen_von: Mapped[str] = mapped_column(String(100))
    vorgeschlagen_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    vorgeschlagen_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    freigegeben_von: Mapped[str | None] = mapped_column(String(100))
    freigegeben_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_rolle: Mapped[str | None] = mapped_column(String(30))
    freigegeben_am: Mapped[datetime | None] = zeitspalte()
    bemerkung: Mapped[str | None]


class Bericht(Basis):
    """Ein verbuchter Bericht des Übergabedienstes. Jeder wird nur einmal verbucht."""

    __tablename__ = "bericht"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(400), unique=True)
    pruefstand: Mapped[str] = mapped_column(String(50))
    zeit: Mapped[datetime] = zeitspalte()  # Beginn des Durchlaufs, nach der Uhr des Messrechners
    verbucht_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    ereignisse: Mapped[int]
    unbekannt: Mapped[int]  # Ereignisse zu einer Fassung, die die Buchführung nicht kennt
    fehler: Mapped[str | None]  # warum er sich nicht lesen liess, dann zählt er keine Ereignisse


class Vergleich(Basis):
    """Ein abgelegter Vergleich mehrerer Dauerläufe. Seine Fassungen sind Prüfberichte."""

    __tablename__ = "vergleich"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    nummer: Mapped[int] = mapped_column(unique=True)  # fortlaufend ohne Lücken: VB-0001
    angelegt_am: Mapped[datetime] = zeitspalte(server_default=func.now())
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
    erstellt_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    erstellt_von: Mapped[str] = mapped_column(String(100))
    erstellt_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_am: Mapped[datetime | None] = zeitspalte()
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
        CheckConstraint(bedingung("art", Weitergabeart), name="art"),
        # Wer eine Fassung nicht weitergibt, sagt warum
        CheckConstraint("art = 'weitergegeben' OR bemerkung IS NOT NULL", name="grund"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pruefbericht_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.pruefbericht.id"), index=True)
    empfaenger: Mapped[str] = mapped_column(String(200))
    art: Mapped[Weitergabeart] = mapped_column(String(20))
    am: Mapped[date] = mapped_column(Date)
    bemerkung: Mapped[str | None]
    erfasst_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    erfasst_von: Mapped[str] = mapped_column(String(100))
    erfasst_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class Ereignis(Basis):
    """Jede Statusänderung einer Datei, damit Löschungen und Quarantäne nachvollziehbar sind."""

    __tablename__ = "ereignis"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    datei_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.datei.id"), index=True)
    zeit: Mapped[datetime] = zeitspalte(server_default=func.now())
    status_alt: Mapped[Status | None] = mapped_column(String(20))
    status_neu: Mapped[Status] = mapped_column(String(20))
    grund: Mapped[str | None]
    wer: Mapped[str | None] = mapped_column(String(100))
    wer_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class Abgleichslauf(Basis):
    """Ein Lauf des Abgleichs zwischen Speicher und Buchführung, auch wenn er nichts fand."""

    __tablename__ = "abgleich"
    __table_args__ = {"schema": BUCH}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    zeit: Mapped[datetime] = zeitspalte(server_default=func.now(), index=True)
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
