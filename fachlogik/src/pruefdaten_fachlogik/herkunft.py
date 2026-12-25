"""Woher ein Kennwert kommt: der Quelltext der Rechenvorschrift und wo darin was gerechnet wird.

Die Plattform legt beides mit der Version ab, wenn sie zum ersten Mal mit ihr rechnet. So
lässt sich später zeigen, wie eine Version gerechnet hat, und zwei Versionen vergleichen.
Dafür muss eine Version genau einen Code haben: Die Prüfdateien halten seinen
Fingerabdruck fest, und die Plattform rechnet nicht, wenn er vom abgelegten abweicht.
Kommentare und Docstrings zählen dabei nicht mit.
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
    "steifigkeit.py",
    "verzeichnis.py",
    "rechnungen.py",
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
    "steifigkeit": ("Steifigkeit", "steifigkeit.py", "steifigkeit"),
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
    """SHA-256 über den Code aller Dateien, ohne Kommentare, Docstrings und Formatierung.

    Gleich heisst: Python führt dasselbe aus. Ein neuer Kommentar oder eine anders
    umbrochene Zeile braucht so keine neue Version, jede Änderung am Code schon. Grundlage
    ist der Syntaxbaum. Ein neues Python kann ihn anders darstellen: Dann meldet die
    Pipeline einen geänderten Fingerabdruck, obwohl der Code gleich ist.
    """
    summe = hashlib.sha256()
    for name in sorted(dateien):
        baum = _ohne_docstrings(ast.parse(dateien[name]))
        code = ast.dump(baum, include_attributes=False, show_empty=True)
        summe.update(f"{name}\0{code}\0".encode())
    return summe.hexdigest()


def _ohne_docstrings(baum: ast.Module) -> ast.Module:
    """Entfernt den Text am Anfang von Datei, Klasse und Funktion. Er ändert nichts am Lauf."""
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            erstes = knoten.body[0] if knoten.body else None
            if (
                isinstance(erstes, ast.Expr)
                and isinstance(erstes.value, ast.Constant)
                and isinstance(erstes.value.value, str)
            ):
                knoten.body = knoten.body[1:] or [ast.Pass()]
    return baum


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
