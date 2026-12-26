"""Regeln: Welches Prüfstandsprogramm hat eine Datei geschrieben, und was bedeutet welcher Kanal?

Die Regeln sind Daten, kein Code. Sie stehen mit ihren Fassungen in der Datenbank
(buch.regel) und lassen sich in der Oberfläche ändern: vorschlagen, an den letzten Dateien
ansehen, freigeben. GRUNDSTOCK ist der Stand, mit dem jede Datenbank beginnt (Migration
0016), und die Grundlage der Tests.

Erkannt wird an der Struktur der Datei (Gruppe und Pflichtkanäle), nicht an einem Namen
im Dateikopf: Auf den darf man sich bei echten Prüfständen nicht verlassen. Ein Prüfstand
kann Ausnahmen von der Regel seines Programms haben, etwa einen anderen Aufnehmer.

Diese Datei kennt kein Dateiformat und keine Datenbank. Sie lässt sich deshalb ohne
Messdateien testen.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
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
    "weg_soll",
    "weg",
    "geschwindigkeit",
    "drehmoment_soll",
    "drehmoment_ist",
    "druck_soll",
    "druck_ist",
    "temperatur_soll",
    "temperatur",
    "feuchte_soll",
    "feuchte_ist",
    "schwingspiel",
]


# Was eine Regel im Dateikopf finden kann, in einheitlicher Benennung
STAMMDATEN = (
    "pruefstand",
    "auftrag",
    "projekt",
    "versuch_id",
    "pruefling",
    "lastzyklus",
    "lastzyklen_geplant",
    "startzeit",
)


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
    # Kanäle, die bekannt sind und bewusst nicht verwendet werden
    ohne: frozenset[str] = frozenset()
    # Kanal -> Einheit, die gilt, was immer am Kanal steht (ein Aufnehmer in kN, der es
    # nicht in die Datei schreibt)
    feste_einheiten: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Ausnahme:
    """Was an einem Prüfstand anders ist als in der Regel seines Programms."""

    kanaele: dict[str, str] = field(default_factory=dict)  # zusätzlich oder anders zugeordnet
    ohne: frozenset[str] = frozenset()  # an diesem Prüfstand nicht verwenden
    feste_einheiten: dict[str, str] = field(default_factory=dict)

    def angewendet(self, p: Programm) -> Programm:
        return replace(
            p,
            kanaele={k: s for k, s in (p.kanaele | self.kanaele).items() if k not in self.ohne},
            ohne=(p.ohne | self.ohne) - self.kanaele.keys(),
            feste_einheiten=p.feste_einheiten | self.feste_einheiten,
        )


@dataclass(frozen=True)
class Regelwerk:
    """Die freigegebenen Regeln aller Programme und die Ausnahmen der Prüfstände."""

    programme: tuple[Programm, ...]
    ausnahmen: Mapping[tuple[str, str], Ausnahme] = field(default_factory=dict)
    # Woher jede Regel kommt: (Programm, Prüfstand oder None) -> Kennung in der Datenbank
    kennungen: Mapping[tuple[str, str | None], int] = field(default_factory=dict)

    def fuer(self, pruefstand: str) -> tuple[Programm, ...]:
        """Die Regeln, wie sie an diesem Prüfstand gelten."""
        return tuple(
            a.angewendet(p) if (a := self.ausnahmen.get((p.name, pruefstand))) else p
            for p in self.programme
        )

    def herkunft(self, programm: str, pruefstand: str) -> tuple[int | None, int | None]:
        """Kennung der Regel des Programms und, falls es eine gibt, der Ausnahme."""
        return (
            self.kennungen.get((programm, None)),
            self.kennungen.get((programm, pruefstand)),
        )


GRUNDSTOCK = (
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
    Programm(
        name="AxisLab",
        gruppe="Bench",
        kanaele={
            "Time": "zeit",
            "Stroke.Set": "weg_soll",
            "Stroke.Act": "weg",
            "Force.Act": "kraft_ist",
            "Torque.Set": "drehmoment_soll",
            "Torque.Act": "drehmoment_ist",
            "Press.Set": "druck_soll",
            "Press.Act": "druck_ist",
            "Temp.Set": "temperatur_soll",
            "Temp.Act": "temperatur",
            "Humid.Set": "feuchte_soll",
            "Humid.Act": "feuchte_ist",
        },
        pflicht=frozenset({"Time", "Stroke.Act", "Torque.Act"}),
        stammdaten={
            "pruefstand": "Bench",
            "auftrag": "Order",
            "projekt": "Project",
            "versuch_id": "Test",
            "pruefling": "Specimen",
            "lastzyklus": "Cycle",
            "lastzyklen_geplant": "CyclesPlanned",
            "startzeit": "Start",
        },
        einheit="Unit",
    ),
)
GRUNDREGELWERK = Regelwerk(GRUNDSTOCK)


def klassifiziere(kanaele: list[Kanal], programme: Sequence[Programm]) -> str:
    """Name des Programms oder "unbekannt".

    Passen mehrere Regeln, ist das ein Fehler und keine Frage der Reihenfolge: Welche
    gilt, muss jemand entscheiden.
    """
    passend = [
        p.name
        for p in programme
        if p.pflicht <= {k["kanal"] for k in kanaele if k["gruppe"] == p.gruppe}
    ]
    if len(passend) > 1:
        raise ValueError(f"Mehrere Regeln passen auf die Datei: {', '.join(sorted(passend))}")
    return passend[0] if passend else UNBEKANNT


def nicht_zugeordnet(p: Programm, kanaele: list[Kanal]) -> list[str]:
    """Kanäle in der Gruppe des Programms, die keine Regel kennt."""
    bekannt = p.kanaele.keys() | p.ohne
    return [k["kanal"] for k in kanaele if k["gruppe"] == p.gruppe and k["kanal"] not in bekannt]


def beschreibe(
    eigenschaften: dict[str, Wert], kanaele: list[Kanal], programme: Sequence[Programm]
) -> dict[str, Wert]:
    """Programm, Stammdaten und Zeitachse einer Datei in einheitlicher Form."""
    name = klassifiziere(kanaele, programme)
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
    p = next(p for p in programme if p.name == name)
    for ziel, quelle in p.stammdaten.items():
        ergebnis[ziel] = eigenschaften.get(quelle)
    # Ohne Zeitkanal steht die Zeitachse als Eigenschaft am Kraftkanal (Waveform)
    if "zeit" not in p.kanaele.values():
        kraftkanal = next(k for k, s in p.kanaele.items() if s == "kraft_ist")
        eig = next(
            (
                k.get("eigenschaften", {})
                for k in kanaele
                if k["gruppe"] == p.gruppe and k["kanal"] == kraftkanal
            ),
            None,
        )
        if eig is None:
            raise ValueError(
                f"Der Kraftkanal «{kraftkanal}» fehlt in der Datei, an ihm stünde die Zeitachse"
            )
        ergebnis["wf_start"] = _zahl(eig.get("wf_start_offset", 0.0))
        ergebnis["wf_schritt"] = _zahl(eig.get("wf_increment"))
        ergebnis["startzeit"] = eig.get("wf_start_time")
    return ergebnis


def _zahl(wert: Wert) -> float:
    if wert is None:
        raise ValueError("Die Zeitachse fehlt in den Eigenschaften des Kraftkanals")
    return float(wert)


def einheiten(p: Programm, kanaele: list[Kanal]) -> dict[str, str]:
    """Je Signal die Einheit der Datei. Signale ohne Angabe fehlen: Für sie gilt das Verzeichnis.

    Eine feste Einheit gilt vor dem, was am Kanal steht.
    """
    gefunden: dict[str, str] = {}
    for k in kanaele:
        signal = p.kanaele.get(k["kanal"]) if k["gruppe"] == p.gruppe else None
        if signal is None:
            continue
        einheit = p.feste_einheiten.get(k["kanal"])
        if einheit is None and p.einheit is not None:
            am_kanal = k.get("eigenschaften", {}).get(p.einheit)
            einheit = None if am_kanal is None else str(am_kanal)
        if einheit is not None:
            gefunden[signal] = einheit
    return gefunden


@dataclass(frozen=True)
class Lesart:
    """Wie die Regeln einen Dateiaufbau lesen, ohne die Messwerte: für die Vorschau."""

    programm: str | None  # None: keine oder mehrere Regeln passen
    fehler: str | None
    signale: tuple[str, ...] = ()  # zugeordnet und in der Datei vorhanden
    ohne_zuordnung: tuple[str, ...] = ()
    einheiten: dict[str, str] = field(default_factory=dict)  # aus der Datei oder fest
    stammdaten: dict[str, Wert] = field(default_factory=dict)


def lies_aufbau(
    eigenschaften: dict[str, Wert], kanaele: list[Kanal], programme: Sequence[Programm]
) -> Lesart:
    try:
        b = beschreibe(eigenschaften, kanaele, programme)
    except ValueError as fehler:
        return Lesart(None, str(fehler))
    name = str(b["software"])
    if name == UNBEKANNT:
        gruppen = sorted({k["gruppe"] for k in kanaele})
        grund = f"Keine Regel passt auf die Datei (Gruppen: {', '.join(gruppen) or 'keine'})"
        return Lesart(None, grund)
    p = next(p for p in programme if p.name == name)
    vorhanden = {k["kanal"] for k in kanaele if k["gruppe"] == p.gruppe}
    return Lesart(
        programm=name,
        fehler=None,
        signale=tuple(sorted(s for k, s in p.kanaele.items() if k in vorhanden)),
        ohne_zuordnung=tuple(nicht_zugeordnet(p, kanaele)),
        einheiten=einheiten(p, kanaele),
        stammdaten={z: b[z] for z in STAMMDATEN if b.get(z) is not None},
    )
