"""Der Prüfkörper: ein Zugstab mit schlanker Mitte, aus einem erfundenen Stahl.

Unten eingespannt, oben um einen vorgegebenen Weg verschoben. Der Stahl fliesst, darum rechnet
der Solver nichtlinear, in vielen Inkrementen mit je mehreren Iterationen.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from pruefdaten_datenbank.werte import FeNetz

LAENGE_MM = 60.0
BREITE_MM = 10.0
SCHLANKER = 0.3  # um so viel schmaler ist die Mitte
SCHRITTDAUER = 1.0  # Modellzeit je Schritt, ohne Einheit: Es gibt keine Trägheit

# Elemente über die Breite und über die Länge
NETZE: dict[FeNetz, tuple[int, int]] = {"grob": (2, 12), "mittel": (4, 24), "fein": (6, 36)}

_KOPF = "** Synthetischer Pruefkoerper, erzeugt von pruefdaten"
_WERKSTOFF = """*MATERIAL,NAME=STAHL
*ELASTIC
210000,0.3
*PLASTIC
350,0
420,0.02
500,0.1
*SOLID SECTION,ELSET=STAB,MATERIAL=STAHL
*BOUNDARY
UNTEN,1,3"""


@dataclass(frozen=True)
class Eingaben:
    weg_mm: float
    rueckweg_mm: float | None
    netz: FeNetz
    kleinste_weite: float

    @property
    def wege(self) -> list[float]:
        """Das Ziel jedes Schritts."""
        return [self.weg_mm] + ([] if self.rueckweg_mm is None else [self.rueckweg_mm])


def modellzeit_gesamt(rueckweg_mm: float | None) -> float:
    return SCHRITTDAUER * (1 if rueckweg_mm is None else 2)


def lage(netz: FeNetz, knoten: int) -> tuple[float, float, float]:
    """Wo ein Knoten vor der Verformung liegt, in mm. z läuft entlang des Stabs."""
    breit, lang = NETZE[netz]
    k, rest = divmod(knoten - 1, (breit + 1) ** 2)
    j, i = divmod(rest, breit + 1)
    breite = BREITE_MM * (1 - SCHLANKER * (1 - abs(2 * k / lang - 1)))
    return (i / breit - 0.5) * breite, (j / breit - 0.5) * breite, LAENGE_MM * k / lang


def oben(netz: FeNetz) -> range:
    """Die Knoten am verschobenen Ende."""
    breit, lang = NETZE[netz]
    je_schicht = (breit + 1) ** 2
    return range(1 + lang * je_schicht, 1 + (lang + 1) * je_schicht)


def vorderseite(netz: FeNetz) -> list[int]:
    """Die Knoten einer Seitenfläche, Reihe um Reihe von unten nach oben."""
    breit, lang = NETZE[netz]
    return [1 + i + (breit + 1) ** 2 * k for k in range(lang + 1) for i in range(breit + 1)]


def _netz(netz: FeNetz) -> Iterator[str]:
    breit, lang = NETZE[netz]

    def knoten(i: int, j: int, k: int) -> int:
        return 1 + i + (breit + 1) * (j + (breit + 1) * k)

    quer = range(breit + 1)
    yield "*NODE,NSET=ALLE"
    for nummer in range(1, 1 + (breit + 1) ** 2 * (lang + 1)):
        x, y, z = lage(netz, nummer)
        yield f"{nummer},{x:.6f},{y:.6f},{z:.6f}"
    yield "*ELEMENT,TYPE=C3D8,ELSET=STAB"
    element = 0
    for k in range(lang):
        for j in range(breit):
            for i in range(breit):
                element += 1
                ecken = [
                    knoten(i + di, j + dj, k + dk)
                    for dk in (0, 1)
                    for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1))
                ]
                yield ",".join(map(str, [element, *ecken]))
    for name, k in (("UNTEN", 0), ("OBEN", lang)):
        yield f"*NSET,NSET={name}"
        yield from (str(knoten(i, j, k)) for j in quer for i in quer)


def _schritt(ziel_mm: float, kleinste_weite: float) -> str:
    anfang = max(0.1, kleinste_weite)
    return f"""*STEP,NLGEOM,INC=1000
*STATIC
{anfang:g},{SCHRITTDAUER:g},{kleinste_weite:g},{max(0.1, anfang):g}
*BOUNDARY
OBEN,1,2
OBEN,3,3,{ziel_mm:g}
*NODE FILE
U,RF
*EL FILE
S,PEEQ
*END STEP"""


def eingabedatei(e: Eingaben) -> str:
    """Das Modell im Format von CalculiX."""
    schritte = [_schritt(ziel, e.kleinste_weite) for ziel in e.wege]
    return "\n".join([_KOPF, *_netz(e.netz), _WERKSTOFF, *schritte]) + "\n"
