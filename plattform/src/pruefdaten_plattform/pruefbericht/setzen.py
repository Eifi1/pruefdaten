"""Setzt einen Prüfbericht: Daten und Vorlage werden zu TeX, LuaLaTeX macht daraus ein PDF.

Was aus Daten in die Vorlage kommt, wird immer maskiert. Auftrag, Prüfling oder ein Grund
der Quarantäne können beliebigen Text enthalten, TeX sieht davon nur Zeichen. Zusätzlich
darf LuaLaTeX hier keine Befehle ausführen und nur im Arbeitsordner lesen und schreiben
(und in seinen eigenen Paketen und Schriften).
"""

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import jinja2

from pruefdaten_plattform.pruefbericht.daten import verduenne

# Version der Vorlage. Bei jeder sichtbaren Änderung erhöhen: Sie steht in jedem Bericht,
# und aus einem alten Bericht lässt sich dann eine neue Fassung erstellen.
VORLAGE = "1"
ORTSZEIT = ZoneInfo("Europe/Zurich")
FRIST_S = 120
# Der zweite Durchgang kennt Seitenzahlen und Spaltenbreiten aus dem ersten
DURCHGAENGE = 2


class SatzFehler(Exception):
    """LuaLaTeX fehlt oder konnte den Bericht nicht setzen."""


@dataclass(frozen=True)
class Angaben:
    """Was sich zwischen Entwurf und Freigabe ändert. Alles andere bleibt gleich gesetzt."""

    nummer: int
    erstellt_am: datetime
    erstellt_von: str
    freigegeben_am: datetime | None = None
    freigegeben_von: str | None = None
    bemerkung: str | None = None


# --- Text und Zahlen für TeX -------------------------------------------------------------


class Tex(str):
    """Fertiges TeX. Alles andere maskiert die Vorlage beim Einsetzen."""

    __slots__ = ()


_MASKIERT = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_\allowbreak{}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    '"': r"\symbol{34}",
    "`": r"\textasciigrave{}",
    "'": r"\textquotesingle{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
}
# Was die Schrift ausser den lateinischen Zeichen sicher kennt
_WEITERE = set("–—‘’‚“”„«»‹›…•€°µ²³±×÷−")  # noqa: RUF001


def maskiere(text: str) -> Tex:
    """Beliebiger Text als TeX, das genau diese Zeichen zeigt.

    Zeichen, die die Schrift nicht kennt, erscheinen mit ihrer Nummer. TeX liesse sie sonst
    stillschweigend weg, und im Bericht stünde ein falscher Name.
    """
    teile = []
    for zeichen in text:
        if zeichen in _MASKIERT:
            teile.append(_MASKIERT[zeichen])
        elif zeichen.isspace():
            teile.append(" ")
        elif zeichen in _WEITERE or (zeichen.isprintable() and ord(zeichen) < 0x180):
            teile.append(zeichen)
        else:
            teile.append(f"[U+{ord(zeichen):04X}]")
    # In den Angaben zum Dokument würden sonst aus zwei Strichen ein anderer
    return Tex(re.sub("-(?=-)", "-{}", "".join(teile)))


def _einsetzen(wert: object) -> str:
    if isinstance(wert, Tex):
        return wert
    if wert is None:
        return "–"
    return maskiere(str(wert))


def zahl(wert: float | None, stellen: int = 0) -> str:
    """Schweizer Schreibweise: 12’345.6, mit echtem Minuszeichen."""
    if wert is None:
        return "–"
    text = f"{wert:,.{stellen}f}".replace(",", "’")
    if text.startswith("-"):
        # Was auf null gerundet ist, hat kein Vorzeichen
        text = f"−{text[1:]}" if text.strip("-0.’") else text[1:]
    return text


def prozent(anteil: float | None, stellen: int = 1) -> str:
    return "–" if anteil is None else f"{zahl(100 * anteil, stellen)} %"


def stellen(wert: float) -> int:
    """Nachkommastellen, mit denen ein Kennwert etwa vier geltende Stellen zeigt."""
    betrag = abs(wert)
    return 0 if betrag >= 1000 else 1 if betrag >= 100 else 2 if betrag >= 10 else 3


def kennwert(wert: float | None) -> str:
    return "–" if wert is None else zahl(wert, stellen(wert))


def zeit(wert: datetime | str | None) -> str:
    if wert is None:
        return "–"
    moment = datetime.fromisoformat(wert) if isinstance(wert, str) else wert
    return f"{moment.astimezone(ORTSZEIT):%d.%m.%Y, %H:%M}"


def koordinaten(punkte: list[tuple[float, float]], faktor: float = 1.0) -> Tex:
    return Tex(" ".join(f"({x:.10g},{y * faktor:.10g})" for x, y in punkte))


def _umgebung() -> jinja2.Environment:
    # Eigene Klammern, weil { und % in TeX überall vorkommen
    umgebung = jinja2.Environment(
        loader=jinja2.PackageLoader("pruefdaten_plattform.pruefbericht", "vorlagen"),
        block_start_string="<%",
        block_end_string="%>",
        variable_start_string="<<",
        variable_end_string=">>",
        comment_start_string="<#",
        comment_end_string="#>",
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=jinja2.StrictUndefined,
        finalize=_einsetzen,
        autoescape=False,  # maskiert wird für TeX, in _einsetzen
    )
    umgebung.filters |= {
        "zahl": zahl,
        "prozent": prozent,
        "kennwert": kennwert,
        "zeit": zeit,
        "koordinaten": koordinaten,
    }
    return umgebung


_UMGEBUNG = _umgebung()


_STATUS = {
    "eingegangen": "wartet auf Auswertung",
    "geprueft": "Rechenvorschrift nicht freigegeben",
    "quarantaene": "Quarantäne",
    "abgebrochen": "Lauf abgebrochen",
}


def teilung(spanne: float, striche: int = 8) -> int:
    """Abstand der Striche auf der Achse der Lastzyklen: 1, 2 oder 5 mal eine Zehnerpotenz."""
    potenz = 1
    while True:
        for schritt in (potenz, 2 * potenz, 5 * potenz):
            if spanne / schritt <= striche:
                return schritt
        potenz *= 10


def gekuerzt(liste: str, hoechstens: int = 120) -> str:
    """Eine Aufzählung für die Übersicht. Ganz steht sie auf ihrer eigenen Seite."""
    if len(liste) <= hoechstens:
        return liste
    return liste[:hoechstens].rpartition(", ")[0] + " und weitere"


def _aenderungen(vergleich: dict[str, Any] | None) -> dict[str, Any] | None:
    if vergleich is None:
        return None
    kurz = [
        a | {"vorher": gekuerzt(a["vorher"]), "jetzt": gekuerzt(a["jetzt"])}
        for a in vergleich["angaben"]
    ]
    return vergleich | {"angaben": kurz}


def _fuer_die_vorlage(daten: dict[str, Any]) -> dict[str, Any]:
    """Die Daten, dazu was nur das Zeichnen braucht: Achsen, Punktgrösse, verletzte Punkte."""
    reihen = [r["r2"] for r in daten["regelguete"]] + [v["punkte"] for v in daten["verlaeufe"]]
    nummern = [punkt[0] for reihe in reihen for punkt in reihe] or [1]
    von, bis = min(nummern), max(nummern)
    rand = max(0.5, 0.01 * (bis - von))
    return daten | {
        "fehlend_kurz": gekuerzt(daten["fehlend"]),
        "x_von": von - rand,
        "x_bis": bis + rand,
        "x_teilung": teilung(bis - von),
        # Viele Punkte würden zu einem Band verlaufen, dann trägt die Linie allein
        "punktgroesse": 2 if bis - von <= 60 else 0,
        "regelguete": [
            r
            | {
                "r2": verduenne(r["r2"]),
                "abweichung": verduenne(r["abweichung"]),
                "r2_anzahl": sum(p["r2_verletzt"] for p in r["ausserhalb"]),
                "abweichung_anzahl": sum(p["abweichung_verletzt"] for p in r["ausserhalb"]),
                "r2_schlecht": verduenne(
                    [(p["lastzyklus"], p["r2"]) for p in r["ausserhalb"] if p["r2_verletzt"]]
                ),
                "abweichung_schlecht": verduenne(
                    [
                        (p["lastzyklus"], p["abweichung_anteil"])
                        for p in r["ausserhalb"]
                        if p["abweichung_verletzt"]
                    ]
                ),
            }
            for r in daten["regelguete"]
        ],
        "verlaeufe": [v | {"punkte": verduenne(v["punkte"])} for v in daten["verlaeufe"]],
        "aenderungen": _aenderungen(daten.get("aenderungen")),
        "kollektive": [k | {"x_bis": max(10, 1.3 * k["summe"])} for k in daten["kollektive"]],
        "ohne_kennwerte": [
            o | {"status_wort": _STATUS.get(o["status"], o["status"])}
            for o in daten["ohne_kennwerte"]
        ],
    }


def als_tex(daten: dict[str, Any]) -> str:
    """Der Bericht als TeX, ohne Nummer und Freigabe: Die stehen in angaben.tex."""
    return _UMGEBUNG.get_template("einzelbericht.tex.j2").render(
        d=_fuer_die_vorlage(daten), vorlage=VORLAGE
    )


def _angaben_tex(angaben: Angaben) -> str:
    return _UMGEBUNG.get_template("angaben.tex.j2").render(a=angaben)


# --- PDF ---------------------------------------------------------------------------------


def _meldung(protokoll: str) -> str:
    """Der erste Fehler aus dem Protokoll von TeX, mit der Zeile, in der er auftrat."""
    treffer = re.search(r"^! .*?(?=^l\.\d+)^l\.\d+[^\n]*", protokoll, re.MULTILINE | re.DOTALL)
    return treffer[0] if treffer else protokoll[-800:]


def als_pdf(tex: str, angaben: Angaben) -> bytes:
    """Setzt den Bericht. SatzFehler, wenn das nicht geht."""
    with tempfile.TemporaryDirectory(prefix="pruefbericht-") as name:
        ordner = Path(name)
        (ordner / "bericht.tex").write_text(tex, encoding="utf-8")
        (ordner / "angaben.tex").write_text(_angaben_tex(angaben), encoding="utf-8")
        befehl = [
            "lualatex",
            "--no-shell-escape",
            "--interaction=nonstopmode",
            "--halt-on-error",
            "bericht.tex",
        ]
        for _ in range(DURCHGAENGE):
            try:
                lauf = subprocess.run(
                    befehl,
                    cwd=ordner,
                    env={
                        **os.environ,
                        "openin_any": "p",
                        "openout_any": "p",
                        "max_print_line": "1000",
                    },
                    capture_output=True,
                    timeout=FRIST_S,
                    check=False,
                )
            except FileNotFoundError as fehler:
                raise SatzFehler("LuaLaTeX ist hier nicht installiert") from fehler
            except subprocess.TimeoutExpired as fehler:
                raise SatzFehler(f"LuaLaTeX war nach {FRIST_S} s nicht fertig") from fehler
            if lauf.returncode != 0:
                protokoll = lauf.stdout.decode("utf-8", errors="replace")
                raise SatzFehler(f"LuaLaTeX bricht ab: {_meldung(protokoll)}")
        return (ordner / "bericht.pdf").read_bytes()
