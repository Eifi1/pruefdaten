"""Liest mit, was CalculiX während der Rechnung schreibt.

Vier Dateien wachsen mit: In der .cvg steht nach jeder Iteration eine Zeile, in der .sta nach
jedem Inkrement. Ein Versuch, den der Solver verwirft und mit kleinerer Weite wiederholt, trägt
dort ein «U». An welchem Knoten die Restkraft am grössten ist, steht nur in seiner Ausgabe, und
in der .frd stehen die Ergebnisse jedes Inkrements.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from pruefdaten_datenbank.werte import FeNetz
from pruefdaten_plattform.fe.ergebnis import Ergebnisleser, Zustand
from pruefdaten_plattform.fe.solver import AUSGABE, NAME

# Woran CalculiX die Konvergenz üblicherweise misst. In manchen Fällen lockert es die Grenzen
# selbst: Ob ein Inkrement konvergiert ist, sagt darum die .sta, nicht der Vergleich damit.
GRENZE_RESTKRAFT_PROZENT = 0.5
GRENZE_KORREKTUR_PROZENT = 1.0

_ITERATION = re.compile(
    r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+\S+\s+\S+\s*$"
)
_INKREMENT = re.compile(r"^\s*(\d+)\s+(\d+)\s+(\d+)(U?)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$")
_ORT = re.compile(r"largest residual force=.*? in node\s+(\d+) and dof\s+(\d+)")
_VERSION = re.compile(r"CalculiX Version ([\w.]+)")


@dataclass(frozen=True)
class Iteration:
    schritt: int
    inkrement: int
    versuch: int
    iteration: int
    kontaktelemente: int
    restkraft_prozent: float | None
    korrektur_prozent: float | None


@dataclass(frozen=True)
class Ort:
    """Wo die Restkraft einer Iteration am grössten ist."""

    knoten: int
    richtung: int  # 1, 2, 3 für x, y, z


@dataclass(frozen=True)
class Inkrement:
    schritt: int
    inkrement: int
    versuch: int
    konvergiert: bool
    iterationen: int
    modellzeit: float
    schrittzeit: float
    weite: float


def _wert(text: str) -> float | None:
    """Passt eine Zahl nicht in ihre Spalte, schreibt Fortran Sterne."""
    try:
        wert = float(text)
    except ValueError:
        return None
    return wert if abs(wert) < float("inf") else None


def iteration(zeile: str) -> Iteration | None:
    """Eine Zeile der .cvg. None beim Kopf der Tabelle."""
    if (t := _ITERATION.match(zeile)) is None:
        return None
    schritt, inkrement, versuch, nummer, kontakt = (int(t[i]) for i in range(1, 6))
    return Iteration(schritt, inkrement, versuch, nummer, kontakt, _wert(t[6]), _wert(t[7]))


def inkrement(zeile: str) -> Inkrement | None:
    """Eine Zeile der .sta. None beim Kopf der Tabelle."""
    if (t := _INKREMENT.match(zeile)) is None:
        return None
    zeiten = [_wert(t[i]) for i in (6, 7, 8)]
    if None in zeiten:
        return None
    modellzeit, schrittzeit, weite = (z or 0.0 for z in zeiten)
    return Inkrement(
        int(t[1]), int(t[2]), int(t[3]), t[4] == "", int(t[5]), modellzeit, schrittzeit, weite
    )


class Mitleser:
    """Gibt die Zeilen, die seit dem letzten Mal dazukamen. Eine halbe bleibt liegen."""

    def __init__(self, pfad: Path) -> None:
        self.pfad = pfad
        self.gelesen = 0

    def neue(self) -> list[str]:
        try:
            with self.pfad.open("rb") as datei:
                datei.seek(self.gelesen)
                inhalt = datei.read()
        except FileNotFoundError:
            return []  # der Solver hat noch nicht so weit gerechnet
        ganz = inhalt[: inhalt.rfind(b"\n") + 1]
        self.gelesen += len(ganz)
        return ganz.decode("ascii", errors="replace").splitlines()


@dataclass(frozen=True)
class Neues:
    """Was seit dem letzten Mal dazukam.

    Der Solver schreibt seine Dateien nicht im Gleichschritt. Darum gehört der n-te Ort zur n-ten
    Iteration und der n-te Zustand zum n-ten konvergierten Inkrement, auch wenn sie später kommen.
    """

    iterationen: list[Iteration]
    inkremente: list[Inkrement]
    orte: list[Ort]
    zustaende: list[Zustand]
    version: str | None


class Fortschritt:
    """Alle Dateien einer Rechnung."""

    def __init__(self, ordner: Path, netz: FeNetz) -> None:
        self._sta, self._cvg, self._frd = (
            Mitleser(ordner / f"{NAME}.{endung}") for endung in ("sta", "cvg", "frd")
        )
        self._ausgabe = Mitleser(ordner / AUSGABE)
        self._ergebnis = Ergebnisleser(netz)

    def neues(self) -> Neues:
        # Zuerst die Inkremente: Was sie abschliessen, steht dann sicher schon in der .cvg
        inkremente = [neu for zeile in self._sta.neue() if (neu := inkrement(zeile))]
        iterationen = [neue for zeile in self._cvg.neue() if (neue := iteration(zeile))]
        ausgabe = self._ausgabe.neue()
        return Neues(
            iterationen=iterationen,
            inkremente=inkremente,
            orte=[Ort(int(t[1]), int(t[2])) for zeile in ausgabe if (t := _ORT.search(zeile))],
            zustaende=list(self._ergebnis.lies(self._frd.neue())),
            version=next((t[1] for zeile in ausgabe if (t := _VERSION.search(zeile))), None),
        )


def fehlermeldung(ausgabe: str) -> str | None:
    """Der erste Fehler, den CalculiX nennt, in einer Zeile."""
    treffer = re.search(r"\*ERROR.*?(?=\n\s*\n|\n\s*\*|\Z)", ausgabe, re.DOTALL)
    if treffer is None:
        return None
    # Auf die Ergebnisdatei verweist er vergeblich, sie wird nicht aufgehoben
    zeilen = [zeile for zeile in treffer[0].splitlines() if "frd file" not in zeile]
    return " ".join(" ".join(zeilen).split())
