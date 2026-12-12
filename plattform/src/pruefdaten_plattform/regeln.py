"""Regeln: Welches Prüfstandsprogramm hat eine Datei geschrieben, und was bedeutet welcher Kanal?

Die Regeln sind Daten, kein Code. Ein neues Programm ist ein neuer Eintrag in PROGRAMME.
Erkannt wird an der Struktur der Datei (Gruppe und Pflichtkanäle), nicht an einem Namen
im Dateikopf: Auf den darf man sich bei echten Prüfständen nicht verlassen.

Diese Datei kennt kein Dateiformat. Sie lässt sich deshalb ohne Messdateien testen.
"""

from dataclasses import dataclass
from typing import NotRequired, TypedDict

type Wert = str | float | None


class Kanal(TypedDict):
    """Ein Kanal, wie er in der Messdatei steht."""

    gruppe: str
    kanal: str
    eigenschaften: NotRequired[dict[str, Wert]]


UNBEKANNT = "unbekannt"
SIGNALE = ["zeit", "kraft", "weg", "temperatur", "zyklus"]


@dataclass(frozen=True)
class Programm:
    name: str
    gruppe: str
    kanaele: dict[str, str]  # Kanalname in der Datei -> einheitliches Signal
    pflicht: frozenset[str]  # diese Kanäle müssen vorhanden sein
    stammdaten: dict[str, str]  # einheitlicher Name -> Eigenschaft im Dateikopf


PROGRAMME = [
    Programm(
        name="RigControl",
        gruppe="Messung",
        kanaele={"Zeit_s": "zeit", "Kraft_N": "kraft", "Weg_mm": "weg", "Temp_C": "temperatur"},
        pflicht=frozenset({"Zeit_s", "Kraft_N"}),
        stammdaten={"pruefstand": "Pruefstand", "versuch_id": "Versuch", "pruefling": "Pruefling"},
    ),
    Programm(
        name="TestSuite",
        gruppe="Data",
        kanaele={"Force": "kraft", "Displacement": "weg", "Temperature": "temperatur"},
        pflicht=frozenset({"Force"}),
        stammdaten={"pruefstand": "rig", "versuch_id": "test_id", "pruefling": "specimen"},
    ),
    Programm(
        name="DuraLab",
        gruppe="raw",
        kanaele={"t": "zeit", "F": "kraft", "s": "weg", "T": "temperatur", "cycle": "zyklus"},
        pflicht=frozenset({"t", "F"}),
        stammdaten={"pruefstand": "Station", "versuch_id": "Run", "pruefling": "Part"},
    ),
]

NACH_NAME = {p.name: p for p in PROGRAMME}


def klassifiziere(kanaele: list[Kanal]) -> str:
    """Name des Programms oder "unbekannt"."""
    for p in PROGRAMME:
        vorhanden = {k["kanal"] for k in kanaele if k["gruppe"] == p.gruppe}
        if p.pflicht <= vorhanden:
            return p.name
    return UNBEKANNT


def beschreibe(eigenschaften: dict[str, Wert], kanaele: list[Kanal]) -> dict[str, Wert]:
    """Programm, Stammdaten und Zeitachse einer Datei in einheitlicher Form."""
    name = klassifiziere(kanaele)
    ergebnis: dict[str, Wert] = {
        "software": name,
        "pruefstand": None,
        "versuch_id": None,
        "pruefling": None,
        "wf_start": None,
        "wf_schritt": None,
    }
    if name == UNBEKANNT:
        return ergebnis
    p = NACH_NAME[name]
    for ziel, quelle in p.stammdaten.items():
        ergebnis[ziel] = eigenschaften.get(quelle)
    # Ohne Zeitkanal steht die Zeitachse als Eigenschaft am Kraftkanal (Waveform)
    if "zeit" not in p.kanaele.values():
        kraftkanal = next(k for k, s in p.kanaele.items() if s == "kraft")
        eig = next(
            k.get("eigenschaften", {})
            for k in kanaele
            if k["gruppe"] == p.gruppe and k["kanal"] == kraftkanal
        )
        ergebnis["wf_start"] = _zahl(eig.get("wf_start_offset", 0.0))
        ergebnis["wf_schritt"] = _zahl(eig["wf_increment"])
    return ergebnis


def _zahl(wert: Wert) -> float:
    if wert is None:
        raise ValueError("Die Zeitachse fehlt in den Eigenschaften des Kanals")
    return float(wert)


def zuordnung() -> list[tuple[str, str, str, str]]:
    """Alle Regeln als Tabelle: (software, gruppe, kanal, signal)."""
    return [
        (p.name, p.gruppe, kanal, signal) for p in PROGRAMME for kanal, signal in p.kanaele.items()
    ]
