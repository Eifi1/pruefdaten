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
SIGNALE = [
    "zeit",
    "kraft_soll",
    "kraft_ist",
    "weg",
    "geschwindigkeit",
    "temperatur",
    "schwingspiel",
]


@dataclass(frozen=True)
class Programm:
    name: str
    gruppe: str
    kanaele: dict[str, str]  # Kanalname in der Datei -> einheitliches Signal
    pflicht: frozenset[str]  # diese Kanäle müssen vorhanden sein
    stammdaten: dict[str, str]  # einheitlicher Name -> Eigenschaft im Dateikopf
    # Eigenschaft des Kanals, in der seine Einheit steht. Ohne Angabe schreibt das Programm
    # in den Einheiten des Verzeichnisses.
    einheit: str | None = None


PROGRAMME = [
    Programm(
        name="RigControl",
        gruppe="Messung",
        kanaele={
            "Zeit_s": "zeit",
            "Kraft_Soll_N": "kraft_soll",
            "Kraft_Ist_N": "kraft_ist",
            "Weg_mm": "weg",
            "Geschw_mm_s": "geschwindigkeit",
            "Temp_C": "temperatur",
        },
        pflicht=frozenset({"Zeit_s", "Kraft_Ist_N"}),
        stammdaten={
            "pruefstand": "Pruefstand",
            "auftrag": "Auftrag",
            "projekt": "Projekt",
            "versuch_id": "Versuch",
            "pruefling": "Pruefling",
            "lastzyklus": "Lastzyklus",
            "lastzyklen_geplant": "Lastzyklen_geplant",
            "startzeit": "Startzeit",
        },
        einheit="Einheit",
    ),
    Programm(
        name="TestSuite",
        gruppe="Data",
        kanaele={
            "Force_Cmd": "kraft_soll",
            "Force": "kraft_ist",
            "Displacement": "weg",
            "Velocity": "geschwindigkeit",
            "Temperature": "temperatur",
        },
        pflicht=frozenset({"Force"}),
        stammdaten={
            "pruefstand": "rig",
            "auftrag": "order",
            "projekt": "project",
            "versuch_id": "test_id",
            "pruefling": "specimen",
            "lastzyklus": "block",
            "lastzyklen_geplant": "blocks_planned",
        },
        einheit="unit_string",
    ),
    Programm(
        name="DuraLab",
        gruppe="raw",
        kanaele={
            "t": "zeit",
            "F_set": "kraft_soll",
            "F": "kraft_ist",
            "s": "weg",
            "T": "temperatur",
            "cycle": "schwingspiel",
        },
        pflicht=frozenset({"t", "F"}),
        stammdaten={
            "pruefstand": "Station",
            "auftrag": "Job",
            "projekt": "Project",
            "versuch_id": "Run",
            "pruefling": "Part",
            "lastzyklus": "Seq",
            "lastzyklen_geplant": "SeqTotal",
            "startzeit": "Started",
        },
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
        "auftrag": None,
        "projekt": None,
        "versuch_id": None,
        "pruefling": None,
        "lastzyklus": None,
        "lastzyklen_geplant": None,
        "startzeit": None,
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
        kraftkanal = next(k for k, s in p.kanaele.items() if s == "kraft_ist")
        eig = next(
            k.get("eigenschaften", {})
            for k in kanaele
            if k["gruppe"] == p.gruppe and k["kanal"] == kraftkanal
        )
        ergebnis["wf_start"] = _zahl(eig.get("wf_start_offset", 0.0))
        ergebnis["wf_schritt"] = _zahl(eig.get("wf_increment"))
        ergebnis["startzeit"] = eig.get("wf_start_time")
    return ergebnis


def _zahl(wert: Wert) -> float:
    if wert is None:
        raise ValueError("Die Zeitachse fehlt in den Eigenschaften des Kraftkanals")
    return float(wert)


def einheiten(programm: str, kanaele: list[Kanal]) -> dict[str, str]:
    """Je Signal die Einheit, die in der Datei steht. Signale ohne Angabe fehlen."""
    p = NACH_NAME[programm]
    if p.einheit is None:
        return {}
    gefunden: dict[str, str] = {}
    for k in kanaele:
        signal = p.kanaele.get(k["kanal"]) if k["gruppe"] == p.gruppe else None
        einheit = k.get("eigenschaften", {}).get(p.einheit)
        if signal is not None and einheit is not None:
            gefunden[signal] = str(einheit)
    return gefunden


def zuordnung() -> list[tuple[str, str, str, str]]:
    """Alle Regeln als Tabelle: (software, gruppe, kanal, signal)."""
    return [
        (p.name, p.gruppe, kanal, signal) for p in PROGRAMME for kanal, signal in p.kanaele.items()
    ]
