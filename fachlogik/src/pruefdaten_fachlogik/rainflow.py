"""Schwingspiele zählen: Rainflow nach dem Vier-Punkt-Verfahren.

Ein Schwingspiel ist eine geschlossene Schleife im Signal: Es läuft von einem Wert zu
einem anderen und wieder zurück. Aus «von» und «nach» folgen Schwingbreite, Mittelwert
und Richtung. Nicht zu verwechseln mit dem Lastzyklus: Das ist die ganze Messdatei.

Ablauf:
  1. Umkehrpunkte suchen. Eine Umkehr zählt erst, wenn das Signal um mehr als die
     Hysterese zurückgelaufen ist. So zählt Rauschen nicht mit.
  2. Vier aufeinanderfolgende Umkehrpunkte ansehen. Liegt die innere Spanne innerhalb
     der beiden äusseren, ist sie ein geschlossenes Schwingspiel und wird entnommen.
  3. Was übrig bleibt, ist das Residuum. Es wird verdoppelt und noch einmal gezählt.
     Das behandelt den Lastzyklus als Block, der sich wiederholt. Dann schliesst auch
     das grösste Schwingspiel, und Kollektive mehrerer Messdateien lassen sich addieren.
"""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from pruefdaten_fachlogik import Feld


def umkehrpunkte(werte: Feld, hysterese: float = 0.0) -> list[float]:
    """Die Umkehrpunkte des Signals. Der erste Wert gehört immer dazu."""
    if len(werte) == 0:
        return []
    punkte = [float(werte[0])]
    richtung = 0
    for wert in map(float, werte[1:]):
        if richtung == 0:
            if abs(wert - punkte[0]) > hysterese:
                richtung = 1 if wert > punkte[0] else -1
                punkte.append(wert)
        elif (wert - punkte[-1]) * richtung > 0:
            punkte[-1] = wert  # läuft weiter in dieselbe Richtung
        elif (punkte[-1] - wert) * richtung > hysterese:
            punkte.append(wert)
            richtung = -richtung
    return punkte


def vier_punkt(punkte: list[float]) -> tuple[list[tuple[float, float]], list[float]]:
    """Geschlossene Schwingspiele als (von, nach) und das Residuum."""
    spiele: list[tuple[float, float]] = []
    stapel: list[float] = []
    for punkt in punkte:
        stapel.append(punkt)
        while len(stapel) >= 4:
            a, b, c, d = stapel[-4:]
            innen = abs(c - b)
            if innen <= abs(b - a) and innen <= abs(d - c):
                spiele.append((b, c))
                del stapel[-3:-1]
            else:
                break
    return spiele, stapel


def schwingspiele(werte: Feld, hysterese: float) -> Feld:
    """Alle Schwingspiele des Signals als Tabelle mit den Spalten von und nach."""
    geschlossen, residuum = vier_punkt(umkehrpunkte(werte, hysterese))
    # Residuum verdoppeln. An der Nahtstelle neu nach Umkehrpunkten suchen, weil der
    # letzte Punkt dort keine Umkehr mehr sein muss.
    wiederholt = umkehrpunkte(np.array(residuum + residuum), 0.0)
    aus_residuum, _ = vier_punkt(wiederholt)
    alle = np.array(geschlossen + aus_residuum, dtype=np.float64).reshape(-1, 2)
    return alle[schwingbreite(alle) > hysterese]


def schwingbreite(spiele: Feld) -> Feld:
    return np.abs(spiele[:, 1] - spiele[:, 0])


def mittelwert(spiele: Feld) -> Feld:
    return (spiele[:, 0] + spiele[:, 1]) / 2


@dataclass(frozen=True)
class Kollektiv:
    """Anzahl Schwingspiele je Klasse von (Zeile) und Klasse nach (Spalte).

    Oberhalb der Diagonale stehen die Schwingspiele, die steigend beginnen, unterhalb die
    fallenden. Auf der Diagonale steht nichts, weil die Hysterese eine Klassenbreite ist.

    Die Richtung ist nur bei einer Schleife bestimmt, die in einer grösseren liegt. Bei
    einer Folge gleich grosser Schwingspiele entscheiden kleinste Unterschiede zwischen
    den Spitzen, also das Rauschen. Wer die Richtung nicht braucht, zählt beide Hälften
    zusammen: gefaltet().
    """

    anzahl: npt.NDArray[np.int64]
    ausserhalb: int  # Schwingspiele jenseits der Klassengrenzen, sie fehlen in anzahl

    @property
    def summe(self) -> int:
        return int(self.anzahl.sum()) + self.ausserhalb

    def gefaltet(self) -> npt.NDArray[np.int64]:
        """Ohne Richtung: Zeile ist der untere Wert, Spalte der obere."""
        return np.triu(self.anzahl + self.anzahl.T)


def kollektiv(spiele: Feld, grenzen: Feld) -> Kollektiv:
    """Klassiert von und nach in dieselben festen Klassen."""
    anzahl, _, _ = np.histogram2d(spiele[:, 0], spiele[:, 1], bins=(grenzen, grenzen))
    gezaehlt = anzahl.astype(np.int64)
    return Kollektiv(anzahl=gezaehlt, ausserhalb=len(spiele) - int(gezaehlt.sum()))
