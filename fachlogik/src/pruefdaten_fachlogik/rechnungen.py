"""Die einzelnen Rechnungen, jede mit ihrer Kennung und den Signalen, die sie braucht.

Die Version des Pakets sagt, mit welchem Stand ein Kennwert gerechnet wurde. Hier steht, was
sich zwischen zwei Ständen geändert hat: Zwei Versionen rechnen dasselbe, wenn die Kennungen
gleich sind. Nach einer Freigabe rechnet die Plattform darum nur die Dateien nach, die ein
Signal einer geänderten Rechnung enthalten.

Jedes Rechenmodul steht für sich und hat hier seine Nummer. Ändert sich sein Code, steigt
sie, sonst schlagen die Prüfdateien an. Regelkreise und Klassen sind Daten und stehen mit
ihren Werten in der Kennung.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Literal

from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KLASSIERUNG_NACH_MESSGROESSE,
    NACH_SIGNAL,
    REGELKREISE,
)

# Rechenmodul -> Nummer seines Stands
MODULE = {
    "grundkennwerte.py": 1,
    "rainflow.py": 1,
    "regelguete.py": 1,
    "leistung.py": 1,
    "spektrum.py": 1,
    "steifigkeit.py": 1,
}


@dataclass(frozen=True)
class Rechnung:
    name: str
    bezeichnung: str
    kennung: str  # gleich heisst: rechnet dasselbe
    braucht: tuple[str, ...] = ()  # ohne alle diese Signale gibt es keinen Kennwert


@dataclass(frozen=True)
class Unterschied:
    bezeichnung: str
    art: Literal["neu", "geaendert", "entfallen"]
    braucht: tuple[str, ...]

    def betrifft(self, signale: Collection[str]) -> bool:
        return all(s in signale for s in self.braucht)


def _regelguete() -> Iterable[Rechnung]:
    for kreis in REGELKREISE:
        yield Rechnung(
            f"regelguete/{kreis.name}",
            f"Regelgüte {NACH_SIGNAL[kreis.ist_signal].messgroesse}",
            f"regelguete {MODULE['regelguete.py']}, {kreis.einheit}",
            (kreis.soll_signal, kreis.ist_signal),
        )


def _kollektive() -> Iterable[Rechnung]:
    for kanal in KANAELE:
        k = KLASSIERUNG_NACH_MESSGROESSE.get(kanal.messgroesse)
        if k is not None:
            yield Rechnung(
                f"kollektiv/{kanal.signal}",
                f"Kollektiv {kanal.bezeichnung}",
                f"rainflow {MODULE['rainflow.py']}, Klassen {k.fassung}",
                (kanal.signal,),
            )


def rechnungen() -> list[Rechnung]:
    """Alles, was diese Version rechnet."""
    leistung = f"leistung {MODULE['leistung.py']}"
    return [
        Rechnung(
            "grundkennwerte",
            "Minimum, Maximum, Mittelwert",
            f"grundkennwerte {MODULE['grundkennwerte.py']}",
        ),
        Rechnung("leistung", "Leistung und Arbeit", leistung, ("kraft_ist", "geschwindigkeit")),
        Rechnung(
            "hauptfrequenz", "Hauptfrequenz", f"spektrum {MODULE['spektrum.py']}", ("kraft_ist",)
        ),
        Rechnung(
            "steifigkeit",
            "Steifigkeit",
            f"steifigkeit {MODULE['steifigkeit.py']}",
            ("kraft_ist", "weg"),
        ),
        *_regelguete(),
        *_kollektive(),
    ]


def unterschiede(alt: Iterable[Rechnung], neu: Iterable[Rechnung]) -> list[Unterschied]:
    """Was die neue Version anders rechnet als die alte."""
    vorher = {r.name: r for r in alt}
    nachher = {r.name: r for r in neu}
    ergebnis = [
        Unterschied(r.bezeichnung, "geaendert" if name in vorher else "neu", r.braucht)
        for name, r in nachher.items()
        if name not in vorher
        or (vorher[name].kennung, vorher[name].braucht) != (r.kennung, r.braucht)
    ]
    entfallen = [r for name, r in vorher.items() if name not in nachher]
    return ergebnis + [Unterschied(r.bezeichnung, "entfallen", r.braucht) for r in entfallen]
