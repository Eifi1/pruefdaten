"""Rechnet eine FE-Rechnung mit CalculiX und verbucht den Fortschritt, während sie läuft.

Der Solver läuft als eigener Prozess, hier oder auf einem Cluster (solver.py). Jede Iteration
und jedes Inkrement kommt in die Datenbank, sobald der Solver sie schreibt, und von dort über
deren Meldungen in die Oberfläche.
"""

import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import FeFeld, FeInkrement, FeIteration, FeRechnung, FeZustand
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_datenbank.werte import FeStatus
from pruefdaten_plattform.fe.ergebnis import Zustand
from pruefdaten_plattform.fe.mitlesen import Fortschritt, Inkrement, Neues, Ort, fehlermeldung
from pruefdaten_plattform.fe.modell import Eingaben, eingabedatei, modellzeit_gesamt
from pruefdaten_plattform.fe.solver import (
    AUSGABE,
    FEHLT,
    NAME,
    Lauf,
    Rechner,
    SlurmFehler,
    aus_der_umgebung,
)

NACHSEHEN_S = 0.25
# So oft meldet sich ein Lauf, auch wenn nichts Neues da ist, und fragt nach einem Abbruch
LEBENSZEICHEN_S = 10.0
ABBRUCH_FRAGEN_S = 1.0
FRIST_S = 3600.0
NICHT_INSTALLIERT = "CalculiX ist hier nicht installiert"

NICHTS = Neues([], [], [], [], None)


class _Buch:
    """Schreibt den Fortschritt einer Rechnung, fortlaufend nummeriert."""

    def __init__(self, sitzungen: Sitzungen, rechnung_id: int) -> None:
        self.sitzungen = sitzungen
        self.id = rechnung_id
        self.iterationen = 0
        self.inkremente = 0
        self.modellzeit = 0.0
        self.gemeldet = time.monotonic()
        self.wo: str | None = None
        # Was seine Iteration oder sein Inkrement noch nicht hat
        self.orte: list[Ort] = []
        self.verortet = 0
        self.zustaende: list[Zustand] = []
        self.ohne_zustand: list[tuple[int, Inkrement]] = []

    def beginne(self) -> Eingaben | None:
        """Nimmt die Rechnung aus der Reihe. None, wenn sie nicht mehr wartet."""
        with self.sitzungen.begin() as s:
            r = s.scalar(
                update(FeRechnung)
                .where(FeRechnung.id == self.id, FeRechnung.status == "wartet")
                .values(status="rechnet", begonnen_am=func.now(), gemeldet_am=func.now())
                .returning(FeRechnung)
            )
            return r and Eingaben(r.weg_mm, r.rueckweg_mm, r.netz, r.kleinste_weite)

    def verbuche(self, fortschritt: Fortschritt, wo: str) -> None:
        neues = fortschritt.neues()
        faellig = time.monotonic() - self.gemeldet >= LEBENSZEICHEN_S
        if neues == NICHTS and wo == self.wo and not faellig:
            return
        with self.sitzungen.begin() as s:
            self._verlauf(s, neues)
            self._orte(s, neues.orte)
            self._zustaende(s, neues.zustaende)
            werte = {"solver": f"CalculiX {neues.version}"} if neues.version else {}
            s.execute(
                update(FeRechnung)
                .where(FeRechnung.id == self.id)
                .values(gemeldet_am=func.now(), rechnet_auf=wo, **werte)
            )
        self.wo = wo
        self.gemeldet = time.monotonic()

    def _verlauf(self, s: Session, neues: Neues) -> None:
        if neues.iterationen:
            nummeriert = enumerate(neues.iterationen, self.iterationen + 1)
            s.execute(
                insert(FeIteration),
                [{"rechnung_id": self.id, "nummer": n, **asdict(i)} for n, i in nummeriert],
            )
            self.iterationen += len(neues.iterationen)
        if neues.inkremente:
            inkremente = list(enumerate(neues.inkremente, self.inkremente + 1))
            s.execute(
                insert(FeInkrement),
                [{"rechnung_id": self.id, "nummer": n, **asdict(i)} for n, i in inkremente],
            )
            self.inkremente += len(inkremente)
            self.ohne_zustand += [(n, i) for n, i in inkremente if i.konvergiert]
            self.modellzeit = max(self.modellzeit, *(i.modellzeit for _, i in inkremente))

    def _orte(self, s: Session, neue: list[Ort]) -> None:
        self.orte += neue
        while self.orte and self.verortet < self.iterationen:
            ort = self.orte.pop(0)
            self.verortet += 1
            s.execute(
                update(FeIteration)
                .where(FeIteration.rechnung_id == self.id, FeIteration.nummer == self.verortet)
                .values(restkraft_knoten=ort.knoten, restkraft_richtung=ort.richtung)
            )

    def _zustaende(self, s: Session, neue: list[Zustand]) -> None:
        self.zustaende += neue
        while self.zustaende and self.ohne_zustand:
            z = self.zustaende.pop(0)
            nummer, inkrement = self.ohne_zustand.pop(0)
            s.add(
                FeZustand(
                    rechnung_id=self.id,
                    nummer=nummer,
                    kraft_n=z.kraft_n,
                    weg_mm=z.weg_mm,
                    spannung_mpa=z.spannung_mpa,
                    dehnung_prozent=z.dehnung_prozent,
                )
            )
            s.merge(
                FeFeld(
                    rechnung_id=self.id,
                    schritt=inkrement.schritt,
                    modellzeit=inkrement.modellzeit,
                    punkte=[asdict(p) for p in z.vorderseite],
                )
            )

    def abbrechen(self) -> bool:
        with self.sitzungen() as s:
            wunsch = s.scalar(select(FeRechnung.abbruch_am).where(FeRechnung.id == self.id))
        return wunsch is not None

    def beende(self, status: FeStatus, fehler: str | None = None) -> FeStatus:
        with self.sitzungen.begin() as s:
            s.execute(
                update(FeRechnung)
                .where(FeRechnung.id == self.id, FeRechnung.status == "rechnet")
                .values(status=status, fehler=fehler, beendet_am=func.now())
            )
        return status


def _begleite(lauf: Lauf, fortschritt: Fortschritt, buch: _Buch, frist_s: float) -> str | None:
    """Verbucht, bis der Solver fertig ist. Sonst, warum er vorher angehalten werden muss."""
    ende: float | None = None
    naechste_frage = 0.0
    while not lauf.beendet():
        buch.verbuche(fortschritt, lauf.wo)
        jetzt = time.monotonic()
        if jetzt >= naechste_frage:
            if buch.abbrechen():
                return "abbruch"
            naechste_frage = jetzt + ABBRUCH_FRAGEN_S
        if ende is None and lauf.rechnet:  # in der Warteschlange läuft die Frist noch nicht
            ende = jetzt + frist_s
        if ende is not None and jetzt >= ende:
            return "frist"
        time.sleep(NACHSEHEN_S)
    return None


def _loese(e: Eingaben, ordner: Path, buch: _Buch, rechner: Rechner, frist_s: float) -> FeStatus:
    (ordner / f"{NAME}.inp").write_text(eingabedatei(e), encoding="ascii")
    fortschritt = Fortschritt(ordner, e.netz)
    lauf = rechner.starte(ordner, buch.id, frist_s)
    try:
        angehalten = _begleite(lauf, fortschritt, buch, frist_s)
    finally:
        lauf.halte_an()
    buch.verbuche(fortschritt, lauf.wo)
    if angehalten == "abbruch":
        return buch.beende("abgebrochen")
    if angehalten == "frist":
        return buch.beende("gescheitert", f"Nach {frist_s:.0f} s nicht fertig, angehalten")
    ergebnis = lauf.ergebnis()
    if ergebnis is None:
        return buch.beende(
            "gescheitert",
            f"{lauf.wo}: beendet, bevor der Solver fertig war. "
            "Das machen eine Zeitgrenze, ein Ausfall oder ein Abbruch im Cluster",
        )
    if ergebnis == FEHLT:
        return buch.beende("gescheitert", NICHT_INSTALLIERT)
    ausgabe = ordner / AUSGABE
    grund = fehlermeldung(ausgabe.read_text(encoding="utf-8", errors="replace"))
    if ergebnis != 0:
        return buch.beende("gescheitert", grund or f"CalculiX endete mit {ergebnis}")
    if buch.modellzeit < modellzeit_gesamt(e.rueckweg_mm) * (1 - 1e-4):
        return buch.beende("gescheitert", grund or "CalculiX hörte vor dem Ende des Modells auf")
    return buch.beende("fertig")


def rechne(
    sitzungen: Sitzungen,
    rechnung_id: int,
    rechner: Rechner | None = None,
    frist_s: float = FRIST_S,
) -> FeStatus | None:
    """Rechnet, was wartet. None, wenn es das nicht mehr tut, etwa nach einem Abbruch.

    Dass eine Rechnung nicht konvergiert, ist ein Ergebnis und kein technischer Fehler.
    """
    buch = _Buch(sitzungen, rechnung_id)
    eingaben = buch.beginne()
    if eingaben is None:
        return None
    rechner = rechner or aus_der_umgebung()
    try:
        # Über ein Netzlaufwerk lässt sich der Ordner manchmal nicht sofort ganz löschen
        with tempfile.TemporaryDirectory(
            prefix="fe-", dir=rechner.wurzel, ignore_cleanup_errors=True
        ) as ordner:
            return _loese(eingaben, Path(ordner), buch, rechner, frist_s)
    except SlurmFehler as fehler:
        return buch.beende("gescheitert", str(fehler))
    except FileNotFoundError as fehler:
        if fehler.filename in ("sbatch", "squeue", "scancel"):
            return buch.beende(
                "gescheitert", f"Slurm ist hier nicht installiert: {fehler.filename}"
            )
        if (
            fehler.filename
            and rechner.wurzel
            and str(fehler.filename).startswith(str(rechner.wurzel))
        ):
            return buch.beende("gescheitert", f"Den Ordner {rechner.wurzel} gibt es hier nicht")
        return buch.beende("gescheitert", NICHT_INSTALLIERT)
    except BaseException as fehler:
        # Auch wenn jemand den Lauf in der Steuerung anhält: Sonst stünde hier für immer «rechnet»
        buch.beende("gescheitert", f"Der Lauf ist abgebrochen: {type(fehler).__name__}")
        raise
