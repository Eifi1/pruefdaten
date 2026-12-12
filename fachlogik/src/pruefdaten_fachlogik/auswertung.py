"""Alle Kennwerte einer Messdatei in einem Aufruf.

Fehlt ein Signal, fehlen die Kennwerte, die es brauchen. Es wird nichts ersatzweise aus
anderen Signalen abgeleitet.
"""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from pruefdaten_fachlogik import Feld
from pruefdaten_fachlogik.grundkennwerte import Grundkennwerte, grundkennwerte
from pruefdaten_fachlogik.leistung import arbeit, leistung
from pruefdaten_fachlogik.rainflow import Kollektiv, kollektiv, schwingspiele
from pruefdaten_fachlogik.regelguete import Regelguete, regelguete
from pruefdaten_fachlogik.spektrum import hauptfrequenz
from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KLASSIERUNG_NACH_MESSGROESSE,
    NACH_SIGNAL,
    REGELKREISE,
)


@dataclass(frozen=True)
class Dateikennwerte:
    dauer_s: float
    abtastrate_hz: float
    anzahl_schwingspiele: int | None
    steifigkeit_n_je_mm: float | None
    arbeit_j: float | None


@dataclass(frozen=True)
class Ergebnis:
    grund: dict[str, Grundkennwerte]  # je Signal, auch für berechnete Kanäle
    zusatz: dict[tuple[str, str], float]  # je Signal und Kennwertart
    regelguete: dict[str, Regelguete]  # je Regelkreis
    kollektiv: dict[str, Kollektiv]  # je Signal
    datei: Dateikennwerte


def steifigkeit(kraft_n: Feld, weg_mm: Feld) -> float | None:
    """Steigung der Ausgleichsgeraden von Kraft über Weg in N/mm."""
    if float(np.ptp(weg_mm)) == 0.0:
        return None
    return float(np.polyfit(np.asarray(weg_mm, np.float64), np.asarray(kraft_n, np.float64), 1)[0])


def auswerten(signale: Mapping[str, Feld], abtastrate_hz: float) -> Ergebnis:
    """Berechnet alle Kennwerte. Die Signale kommen in den Einheiten des Verzeichnisses."""
    kanaele = {k.signal: signale[k.signal] for k in KANAELE if k.signal in signale}
    if not kanaele:
        raise ValueError("Keines der Signale steht im Verzeichnis")
    laengen = {len(werte) for werte in kanaele.values()}
    if len(laengen) != 1:
        raise ValueError("Die Signale haben verschieden viele Werte")

    arbeit_j = None
    if {"kraft_ist", "geschwindigkeit"} <= kanaele.keys():
        kanaele["leistung"] = leistung(kanaele["kraft_ist"], kanaele["geschwindigkeit"])
        arbeit_j = arbeit(kanaele["leistung"], abtastrate_hz)

    zusatz: dict[tuple[str, str], float] = {}
    if "kraft_ist" in kanaele:
        frequenz = hauptfrequenz(kanaele["kraft_ist"], abtastrate_hz)
        if frequenz is not None:
            zusatz["kraft_ist", "hauptfrequenz"] = frequenz

    kollektive: dict[str, Kollektiv] = {}
    for signal, werte in kanaele.items():
        klassierung = KLASSIERUNG_NACH_MESSGROESSE.get(NACH_SIGNAL[signal].messgroesse)
        if klassierung is not None:
            kollektive[signal] = kollektiv(
                schwingspiele(werte, klassierung.hysterese),
                klassierung.grenzen_schwingbreite,
                klassierung.grenzen_mittelwert,
            )

    return Ergebnis(
        grund={signal: grundkennwerte(werte) for signal, werte in kanaele.items()},
        zusatz=zusatz,
        regelguete={
            kreis.name: regelguete(kanaele[kreis.soll_signal], kanaele[kreis.ist_signal])
            for kreis in REGELKREISE
            if {kreis.soll_signal, kreis.ist_signal} <= kanaele.keys()
        },
        kollektiv=kollektive,
        datei=Dateikennwerte(
            dauer_s=laengen.pop() / abtastrate_hz,
            abtastrate_hz=abtastrate_hz,
            anzahl_schwingspiele=kollektive["kraft_ist"].summe
            if "kraft_ist" in kollektive
            else None,
            steifigkeit_n_je_mm=steifigkeit(kanaele["kraft_ist"], kanaele["weg"])
            if {"kraft_ist", "weg"} <= kanaele.keys()
            else None,
            arbeit_j=arbeit_j,
        ),
    )
