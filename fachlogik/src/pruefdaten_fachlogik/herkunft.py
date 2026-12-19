"""Woher ein Kennwert kommt: der Quelltext der Rechenvorschrift und wo darin was gerechnet wird.

Die Plattform legt beides mit der Version ab, wenn sie zum ersten Mal mit ihr rechnet. So
lässt sich später zeigen, wie eine Version gerechnet hat, und zwei Versionen vergleichen.
Dafür muss eine Version genau einen Quelltext haben: Die Prüfdateien halten seinen
Fingerabdruck fest, und die Plattform rechnet nicht, wenn er vom abgelegten abweicht.
Die Stellen werden aus dem Text gelesen, nicht aus dem geladenen Code: So gehören Text und
Zeilen sicher zusammen.
"""

import ast
import hashlib
from dataclasses import dataclass
from importlib.resources import files

# Was rechnet, in der Reihenfolge zum Lesen. pruefdateien.py prüft nur und fehlt darum.
DATEIEN = (
    "auswertung.py",
    "grundkennwerte.py",
    "rainflow.py",
    "regelguete.py",
    "leistung.py",
    "spektrum.py",
    "verzeichnis.py",
)


@dataclass(frozen=True)
class Stelle:
    kennwert: str  # Schlüssel, unter dem die Oberfläche darauf verweist
    bezeichnung: str
    datei: str
    name: str  # Funktion oder Konstante
    von: int  # erste und letzte Zeile, ab 1
    bis: int


# Schlüssel -> (Bezeichnung, Datei, Name)
_STELLEN = {
    "auswertung": ("Alle Kennwerte einer Messdatei", "auswertung.py", "auswerten"),
    "grundkennwerte": ("Minimum, Maximum, Mittelwert", "grundkennwerte.py", "grundkennwerte"),
    "umkehrpunkte": ("Umkehrpunkte mit Hysterese", "rainflow.py", "umkehrpunkte"),
    "schwingspiele": ("Schwingspiele (Rainflow)", "rainflow.py", "schwingspiele"),
    "kollektiv": ("Kollektiv: Schwingspiele je Klasse", "rainflow.py", "kollektiv"),
    "regelguete": ("Regelgüte: Abweichung und R²", "regelguete.py", "regelguete"),
    "steifigkeit": ("Steifigkeit", "auswertung.py", "steifigkeit"),
    "leistung": ("Leistung", "leistung.py", "leistung"),
    "arbeit": ("Arbeit", "leistung.py", "arbeit"),
    "hauptfrequenz": ("Hauptfrequenz", "spektrum.py", "hauptfrequenz"),
    "regelkreise": ("Regelkreise und ihre Grenzen", "verzeichnis.py", "REGELKREISE"),
    "klassierungen": ("Klassengrenzen der Kollektive", "verzeichnis.py", "KLASSIERUNGEN"),
}


def quelltext() -> dict[str, str]:
    """Die Dateien der Rechenvorschrift, wie sie installiert ist."""
    paket = files("pruefdaten_fachlogik")
    return {name: paket.joinpath(name).read_text(encoding="utf-8") for name in DATEIEN}


def fingerabdruck(dateien: dict[str, str]) -> str:
    """SHA-256 über Namen und Inhalt aller Dateien. Gleich heisst: derselbe Code."""
    summe = hashlib.sha256()
    for name in sorted(dateien):
        summe.update(f"{name}\0{dateien[name]}\0".encode())
    return summe.hexdigest()


def _bereiche(text: str) -> dict[str, tuple[int, int]]:
    """Erste und letzte Zeile jeder Funktion, Klasse und Konstante oben in der Datei."""
    bereiche: dict[str, tuple[int, int]] = {}
    for knoten in ast.parse(text).body:
        anfang = min([knoten.lineno, *(d.lineno for d in getattr(knoten, "decorator_list", []))])
        ende = knoten.end_lineno or knoten.lineno
        if isinstance(knoten, ast.FunctionDef | ast.ClassDef):
            bereiche[knoten.name] = (anfang, ende)
        elif isinstance(knoten, ast.Assign | ast.AnnAssign):
            ziele = knoten.targets if isinstance(knoten, ast.Assign) else [knoten.target]
            for ziel in ziele:
                if isinstance(ziel, ast.Name):
                    bereiche[ziel.id] = (anfang, ende)
    return bereiche


def stellen(dateien: dict[str, str]) -> list[Stelle]:
    """Wo in diesen Dateien welcher Kennwert gerechnet wird."""
    bereiche = {name: _bereiche(text) for name, text in dateien.items()}
    gefunden = []
    for kennwert, (bezeichnung, datei, name) in _STELLEN.items():
        if (bereich := bereiche.get(datei, {}).get(name)) is not None:
            gefunden.append(Stelle(kennwert, bezeichnung, datei, name, *bereich))
    return gefunden
