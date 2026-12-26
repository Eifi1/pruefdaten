"""Das Sternschema der Kennwerte."""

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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pruefdaten_datenbank.modelle.basis import KENNUNG, KENNWERTE, Basis, zeitspalte

# --- Dimensionen -------------------------------------------------------------------------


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
    startzeit: Mapped[datetime | None] = zeitspalte()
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
    freigegeben_am: Mapped[datetime | None] = zeitspalte()
    freigegeben_von: Mapped[str | None] = mapped_column(String(100))
    freigegeben_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    freigegeben_rolle: Mapped[str | None] = mapped_column(String(30))
    bemerkung: Mapped[str | None]
    # Wie die Version rechnet, abgelegt beim ersten Rechnen und danach nie mehr geändert
    quelltext: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    stellen: Mapped[list[dict[str, str | int]] | None] = mapped_column(JSONB)
    quelltext_am: Mapped[datetime | None] = zeitspalte()
    rechnungen: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)  # Name, Kennung, Signale


# --- Fakten ------------------------------------------------------------------------------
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
    berechnet_am: Mapped[datetime] = zeitspalte(server_default=func.now())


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
    berechnet_am: Mapped[datetime] = zeitspalte(server_default=func.now())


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
    berechnet_am: Mapped[datetime] = zeitspalte(server_default=func.now())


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
    berechnet_am: Mapped[datetime] = zeitspalte(server_default=func.now())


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
    berechnet_am: Mapped[datetime] = zeitspalte(server_default=func.now())
