"""Die Diagramme des Vergleichs: eine Linie je Lauf."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pruefdaten_plattform.pruefbericht.daten import (
    Punkt,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.laeufe import Lauf, eine, je_groesse, kreise
from pruefdaten_plattform.pruefbericht.setzen import (
    kennwert,
    prozent,
    verduenne,
    zahl,
)


@dataclass(frozen=True)
class Reihe:
    lauf: int  # bestimmt Farbe und Zeichen, im ganzen Bericht gleich
    angabe: str
    punkte: list[tuple[float, float]]


@dataclass(frozen=True)
class Diagramm:
    ziel: str
    name: str
    angabe: str  # was über dem Diagramm je Lauf steht
    titel: str
    reihen: list[Reihe]
    grenzen: list[float]  # jede verschiedene einmal
    x_bis: float | None = None  # nur beim Kollektiv, dort zählt die Achse Schwingspiele
    genauigkeit: int | None = None  # feste Nachkommastellen der Achse


def _grenzen(
    werte: Sequence[float | None], form: Callable[[float], str]
) -> tuple[list[float], list[str]]:
    """Die verschiedenen Grenzen, und je Lauf ein Zusatz, wenn nicht für alle dieselbe gilt.

    An den Linien selbst stünde kein Name sicher: Zwei Grenzen liegen oft dicht beisammen.
    """
    verschiedene = sorted({w for w in werte if w is not None})
    if len(verschiedene) == 1:
        return verschiedene, ["" for _ in werte]
    return verschiedene, [f", Grenze {form(w)}" if w is not None else "" for w in werte]


def _fein(punkte: Sequence[Punkt], faktor: float = 1.0) -> list[tuple[float, float]]:
    return [(n, w * faktor) for n, w in verduenne(punkte)]


def diagramme(laeufe: Sequence[Lauf]) -> list[Diagramm]:
    ergebnis = []
    for schluessel, kreis in kreise(laeufe):
        name = eine(kreis).name
        if any(r and r.r2 for r in kreis):
            grenzen, zusatz = _grenzen(
                [r.grenze.r2_mindestens if r else None for r in kreis], lambda w: zahl(w, 4)
            )
            ergebnis.append(
                Diagramm(
                    ziel=f"regelguete-{schluessel}-r2",
                    name=f"Regelgüte {name}: R²",
                    angabe="Kleinster Wert je Lauf",
                    titel="R² je Lastzyklus: wie gut der Istwert dem Sollwert folgt. "
                    "Gestrichelt die Grenze",
                    reihen=[
                        Reihe(
                            i,
                            zahl(r.r2_kleinstes[1], 4) + zusatz[i] if r and r.r2_kleinstes else "–",
                            _fein(r.r2) if r else [],
                        )
                        for i, r in enumerate(kreis)
                    ],
                    grenzen=grenzen,
                    genauigkeit=4,
                )
            )
        if any(r and r.abweichung for r in kreis):
            grenzen, zusatz = _grenzen(
                [r.grenze.abweichung_hoechstens if r else None for r in kreis], prozent
            )
            ergebnis.append(
                Diagramm(
                    ziel=f"regelguete-{schluessel}-abweichung",
                    name=f"Regelgüte {name}: grösste Abweichung",
                    angabe="Grösster Wert je Lauf",
                    titel="Grösste Abweichung je Lastzyklus in % der Soll-Amplitude. "
                    "Gestrichelt die Grenze",
                    reihen=[
                        Reihe(
                            i,
                            prozent(r.abweichung_groesste[1]) + zusatz[i]
                            if r and r.abweichung_groesste
                            else "–",
                            _fein(r.abweichung, 100) if r else [],
                        )
                        for i, r in enumerate(kreis)
                    ],
                    grenzen=[100 * w for w in grenzen],
                )
            )
    for nr, (name, einheit, verlaeufe) in enumerate(
        je_groesse([lauf.daten.verlaeufe for lauf in laeufe]), 1
    ):
        ergebnis.append(
            Diagramm(
                ziel=f"verlauf-{nr}",
                name=f"Verlauf: {name}",
                angabe=f"Erster und letzter Wert je Lauf in {einheit}",
                titel=f"{name} in {einheit}",
                reihen=[
                    Reihe(
                        i,
                        f"{kennwert(v.erster[1])} bis {kennwert(v.letzter[1])}" if v else "–",
                        _fein(v.punkte) if v else [],
                    )
                    for i, v in enumerate(verlaeufe)
                ],
                grenzen=[],
            )
        )
    for nr, (name, einheit, kollektive) in enumerate(
        je_groesse([lauf.daten.kollektive for lauf in laeufe]), 1
    ):
        verschieden = len({k.messdateien for k in kollektive if k}) > 1
        ergebnis.append(
            Diagramm(
                ziel=f"kollektiv-{nr}",
                name=f"Kollektiv {name}",
                angabe="Schwingspiele je Lauf, gezählt mit Rainflow",
                titel=f"Schwingbreite in {einheit}, so oft erreicht oder überschritten"
                + (". Mehr Lastzyklen schieben eine Linie nach rechts" if verschieden else ""),
                reihen=[
                    Reihe(
                        i,
                        f"{zahl(k.summe)} in {zahl(k.messdateien)} Messdateien" if k else "–",
                        [(float(n), breite) for n, breite in k.summenlinie] if k else [],
                    )
                    for i, k in enumerate(kollektive)
                ],
                grenzen=[],
                x_bis=max(10, *(1.3 * k.summe for k in kollektive if k)),
            )
        )
    return ergebnis
