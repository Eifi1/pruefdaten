"""Liest eine Messdatei im Format TDMS.

Nur diese Datei kennt das Dateiformat. Sie liefert die Struktur für die Regeln und die
Signale unter einheitlichen Namen und in den Einheiten des Verzeichnisses.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from nptdms import TdmsFile

from pruefdaten_fachlogik import Feld
from pruefdaten_fachlogik.verzeichnis import NACH_SIGNAL
from pruefdaten_plattform import regeln
from pruefdaten_plattform.einheiten import rechne_um
from pruefdaten_plattform.regeln import Kanal, Wert

KENNUNG = b"TDSm"  # damit beginnt jede TDMS-Datei


class NichtLesbar(ValueError):
    """Die Datei ist keine TDMS-Datei oder beschädigt."""


@dataclass(frozen=True)
class Struktur:
    eigenschaften: dict[str, Wert]  # aus dem Dateikopf
    kanaele: list[Kanal]


@dataclass(frozen=True)
class Messung:
    signale: dict[str, Feld]  # nur Signale aus dem Verzeichnis, ohne Zeitachse
    abtastrate_hz: float


def _wert(roh: Any) -> Wert:
    """Eigenschaften kommen als Text, Zahl oder Zeitstempel. Zeitstempel werden Text."""
    if roh is None or isinstance(roh, str):
        return roh
    if isinstance(roh, np.datetime64):
        return str(np.datetime_as_string(roh, unit="us")) + "+00:00"  # TDMS speichert in UTC
    if isinstance(roh, bool | int | float | np.integer | np.floating):
        return float(roh)
    return str(roh)


def _oeffne(pfad: Path, *, nur_struktur: bool) -> TdmsFile:
    # npTDMS liest eine fremde Datei ohne Fehler als leere Messdatei
    with pfad.open("rb") as datei:
        if datei.read(4) != KENNUNG:
            raise NichtLesbar(
                "Die Datei lässt sich nicht als TDMS lesen (die Kennung am Anfang fehlt)"
            )
    try:
        return TdmsFile.read_metadata(pfad) if nur_struktur else TdmsFile.read(pfad)
    except Exception as fehler:
        raise NichtLesbar(
            f"Die Datei lässt sich nicht als TDMS lesen ({type(fehler).__name__}: {fehler})"
        ) from fehler


def lies_struktur(pfad: Path) -> Struktur:
    """Dateikopf, Gruppen und Kanäle. Die Messwerte bleiben auf der Platte."""
    datei = _oeffne(pfad, nur_struktur=True)
    return Struktur(
        eigenschaften={name: _wert(roh) for name, roh in datei.properties.items()},
        kanaele=[
            {
                "gruppe": gruppe.name,
                "kanal": kanal.name,
                "eigenschaften": {name: _wert(roh) for name, roh in kanal.properties.items()},
            }
            for gruppe in datei.groups()
            for kanal in gruppe.channels()
        ],
    )


def _ganz(werte: Feld) -> bool:
    return bool(np.isfinite(werte).all())


def lies_messung(pfad: Path, regel: regeln.Programm, struktur: Struktur) -> Messung:
    """Die Signale der Datei nach der Regel ihres Programms."""
    datei = _oeffne(pfad, nur_struktur=False)
    roh = {
        regel.kanaele[kanal.name]: np.asarray(kanal[:], dtype=np.float64)
        for kanal in datei[regel.gruppe].channels()
        if kanal.name in regel.kanaele
    }
    # Ein einziges NaN macht jeden Kennwert des Kanals zu NaN, und ein Vergleich mit einer
    # Grenze der Regelgüte fällt damit nie auf
    luecken = sorted(kanal for kanal, s in regel.kanaele.items() if s in roh and not _ganz(roh[s]))
    if luecken:
        raise ValueError(f"Messwerte fehlen oder sind unendlich (NaN) in: {', '.join(luecken)}")
    laengen = {len(werte) for werte in roh.values()}
    if len(laengen) != 1:
        raise ValueError("Die Kanäle der Datei haben verschieden viele Werte")
    anzahl = laengen.pop()
    if anzahl < 2:
        raise ValueError("Die Datei enthält weniger als zwei Messwerte")

    if "zeit" in roh:
        dauer = float(roh["zeit"][-1] - roh["zeit"][0])
        if dauer <= 0:
            raise ValueError("Der Zeitkanal läuft nicht vorwärts")
        abtastrate = (anzahl - 1) / dauer
    else:
        schritt = regeln.beschreibe(struktur.eigenschaften, struktur.kanaele, [regel])["wf_schritt"]
        if not isinstance(schritt, float) or schritt <= 0:
            raise ValueError("Die Zeitachse fehlt in den Eigenschaften des Kraftkanals")
        abtastrate = 1 / schritt

    einheiten = regeln.einheiten(regel, struktur.kanaele)
    signale = {
        signal: rechne_um(werte, NACH_SIGNAL[signal].messgroesse, einheiten[signal])
        if signal in einheiten
        else werte
        for signal, werte in roh.items()
        if signal in NACH_SIGNAL
    }
    return Messung(signale=signale, abtastrate_hz=abtastrate)


def als_zeitpunkt(wert: Wert) -> datetime | None:
    """Startzeit aus dem Dateikopf. Eine Angabe ohne Zeitzone gilt als UTC."""
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert)
    except ValueError:
        return None
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=UTC)


def als_json(wert: Any) -> Any:
    """Für JSONB: Es kennt kein NaN und kein Unendlich, solche Werte werden Text."""
    if isinstance(wert, float) and not math.isfinite(wert):
        return str(wert)
    if isinstance(wert, dict):
        return {k: als_json(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [als_json(v) for v in wert]
    return wert
