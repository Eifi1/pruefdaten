"""FE-Rechnungen und ihr Fortschritt, wie ihn der Solver während der Rechnung meldet."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pruefdaten_datenbank.modelle.basis import BUCH, KENNUNG, Basis, zeitspalte
from pruefdaten_datenbank.werte import FeNetz, FeStatus, bedingung


class FeRechnung(Basis):
    """Eine Rechnung am Prüfkörper: was gerechnet wird, wer sie wollte und wie sie steht."""

    __tablename__ = "fe_rechnung"
    __table_args__ = (
        CheckConstraint(bedingung("status", FeStatus), name="status"),
        CheckConstraint(bedingung("netz", FeNetz), name="netz"),
        {"schema": BUCH},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # Verschiebung am oberen Ende: im ersten Schritt dorthin, im zweiten auf den Rückweg.
    # Ohne Rückweg gibt es nur einen Schritt.
    weg_mm: Mapped[float]
    rueckweg_mm: Mapped[float | None]
    netz: Mapped[FeNetz] = mapped_column(String(20))
    kleinste_weite: Mapped[float]  # darunter gibt der Solver auf, als Anteil eines Schritts
    status: Mapped[FeStatus] = mapped_column(String(20), server_default="wartet", index=True)
    solver: Mapped[str | None] = mapped_column(String(100))
    rechnet_auf: Mapped[str | None]  # dieser Rechner, oder Auftrag und Knoten im Cluster
    fehler: Mapped[str | None]
    angelegt_am: Mapped[datetime] = zeitspalte(server_default=func.now())
    angelegt_von: Mapped[str] = mapped_column(String(100))
    angelegt_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))
    begonnen_am: Mapped[datetime | None] = zeitspalte()
    # Lebenszeichen des Laufs, auch wenn der Solver gerade lange an einer Iteration rechnet
    gemeldet_am: Mapped[datetime | None] = zeitspalte()
    beendet_am: Mapped[datetime | None] = zeitspalte()
    # Der Wunsch, abzubrechen. Der Lauf sieht ihn und hält den Solver an.
    abbruch_am: Mapped[datetime | None] = zeitspalte()
    abbruch_von: Mapped[str | None] = mapped_column(String(100))
    abbruch_kennung: Mapped[str | None] = mapped_column(String(KENNUNG))


class FeIteration(Basis):
    """Eine Iteration mit den Grössen, an denen der Solver die Konvergenz misst."""

    __tablename__ = "fe_iteration"
    __table_args__ = {"schema": BUCH}

    rechnung_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.fe_rechnung.id"), primary_key=True)
    nummer: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # über alles
    schritt: Mapped[int]
    inkrement: Mapped[int]
    versuch: Mapped[int]
    iteration: Mapped[int]
    kontaktelemente: Mapped[int]
    restkraft_prozent: Mapped[float | None]  # grösste, an der mittleren Kraft
    korrektur_prozent: Mapped[float | None]  # grösste, am grössten Verschiebungsinkrement
    # Wo die Restkraft am grössten ist, Richtung 1 bis 3 für x, y, z
    restkraft_knoten: Mapped[int | None]
    restkraft_richtung: Mapped[int | None]
    zeit: Mapped[datetime] = zeitspalte(server_default=func.now())


class FeInkrement(Basis):
    """Ein beendetes Inkrement, oder ein Versuch, den der Solver verwarf."""

    __tablename__ = "fe_inkrement"
    __table_args__ = {"schema": BUCH}

    rechnung_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.fe_rechnung.id"), primary_key=True)
    nummer: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # über alles
    schritt: Mapped[int]
    inkrement: Mapped[int]
    versuch: Mapped[int]
    konvergiert: Mapped[bool]
    iterationen: Mapped[int]
    modellzeit: Mapped[float]  # erreicht, über alle Schritte
    schrittzeit: Mapped[float]  # erreicht, in diesem Schritt
    weite: Mapped[float]
    zeit: Mapped[datetime] = zeitspalte(server_default=func.now())


class FeZustand(Basis):
    """Kraft, Weg und Höchstwerte am Ende eines konvergierten Inkrements."""

    __tablename__ = "fe_zustand"
    __table_args__ = (
        ForeignKeyConstraint(
            ["rechnung_id", "nummer"],
            [f"{BUCH}.fe_inkrement.rechnung_id", f"{BUCH}.fe_inkrement.nummer"],
            name="fk_fe_zustand_rechnung_id_fe_inkrement",
        ),
        {"schema": BUCH},
    )

    rechnung_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    nummer: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # des Inkrements
    kraft_n: Mapped[float]
    weg_mm: Mapped[float]
    spannung_mpa: Mapped[float]  # grösste Vergleichsspannung
    dehnung_prozent: Mapped[float]  # grösste plastische Vergleichsdehnung


class FeFeld(Basis):
    """Verformung und Spannung auf der Vorderseite, je Schritt nur der jüngste Stand."""

    __tablename__ = "fe_feld"
    __table_args__ = {"schema": BUCH}

    rechnung_id: Mapped[int] = mapped_column(ForeignKey(f"{BUCH}.fe_rechnung.id"), primary_key=True)
    schritt: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    modellzeit: Mapped[float]
    punkte: Mapped[list[dict[str, float]]] = mapped_column(JSONB)
