"""Kraft, Weg und Spannungen aus der Ergebnisdatei von CalculiX (.frd), Inkrement für Inkrement.

Die Datei wächst mit jedem Inkrement um einen Block je Grösse. Gibt der Solver auf, schreibt er
noch seinen letzten Versuch hinein, aber ohne Spannungen: Ein solches Inkrement bleibt unfertig
und kommt hier nie heraus.
"""

import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from pruefdaten_datenbank.werte import FeNetz
from pruefdaten_plattform.fe.modell import lage, oben, vorderseite

# Verschiebung, Spannung, Knotenkraft und plastische Vergleichsdehnung, wie CalculiX sie nennt
_GROESSEN = ("DISP", "STRESS", "FORC", "PE")
_KNOTEN = slice(3, 13)
_BREITE = 12

type _Werte = dict[int, list[float]]


@dataclass(frozen=True)
class Punkt:
    """Ein Knoten der Vorderseite: wo er war, wie weit er sich verschob, was dort anliegt."""

    x: float
    z: float
    ux: float
    uz: float
    spannung_mpa: float


@dataclass(frozen=True)
class Zustand:
    """Der Prüfkörper am Ende eines Inkrements."""

    kraft_n: float  # am oberen Ende, Zug ist positiv
    weg_mm: float
    spannung_mpa: float  # grösste Vergleichsspannung nach von Mises
    dehnung_prozent: float  # grösste plastische Vergleichsdehnung
    vorderseite: list[Punkt]


def vergleichsspannung(s: list[float]) -> float:
    """Nach von Mises, aus xx, yy, zz, xy, yz, zx."""
    xx, yy, zz, xy, yz, zx = s
    normal = (xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2
    return math.sqrt(normal / 2 + 3 * (xy**2 + yz**2 + zx**2))


def _zustand(netz: FeNetz, bloecke: dict[str, _Werte]) -> Zustand:
    weg, kraft, dehnung = bloecke["DISP"], bloecke["FORC"], bloecke["PE"]
    spannung = {n: vergleichsspannung(s) for n, s in bloecke["STRESS"].items()}
    enden = oben(netz)
    punkte = []
    for n in vorderseite(netz):
        x, _, z = lage(netz, n)
        punkte.append(Punkt(x, z, weg[n][0], weg[n][2], spannung[n]))
    return Zustand(
        kraft_n=sum(kraft[n][2] for n in enden),
        weg_mm=sum(weg[n][2] for n in enden) / len(enden),
        spannung_mpa=max(spannung.values()),
        dehnung_prozent=100 * max(d[0] for d in dehnung.values()),
        vorderseite=punkte,
    )


class Ergebnisleser:
    """Setzt aus den Zeilen der .frd die Zustände zusammen, auch über mehrere Aufrufe."""

    def __init__(self, netz: FeNetz) -> None:
        self.netz = netz
        self._bloecke: dict[str, _Werte] = {}
        self._offen: str | None = None

    def lies(self, zeilen: Iterable[str]) -> Iterator[Zustand]:
        for zeile in zeilen:
            if zeile.startswith(" -4"):
                name = zeile.split()[1]
                if name == "DISP":  # damit beginnt ein Inkrement
                    self._bloecke = {}
                self._offen = name if name in _GROESSEN else None
                if self._offen:
                    self._bloecke[name] = {}
            elif self._offen is None:
                continue
            elif zeile.startswith(" -1"):
                werte = zeile[_KNOTEN.stop :].rstrip()
                self._bloecke[self._offen][int(zeile[_KNOTEN])] = [
                    float(werte[i : i + _BREITE]) for i in range(0, len(werte), _BREITE)
                ]
            elif zeile.startswith(" -3"):
                self._offen = None
                if len(self._bloecke) == len(_GROESSEN):
                    yield _zustand(self.netz, self._bloecke)
                    self._bloecke = {}
