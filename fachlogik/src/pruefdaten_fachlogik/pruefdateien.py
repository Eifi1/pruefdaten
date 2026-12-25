"""Prüfdateien: gespeicherte Signale mit bestätigten Kennwerten.

Eine Prüfdatei ist eine .npz-Datei mit den Signalen und der Abtastrate. Daneben liegt
erwartet.json mit den Kennwerten, die für eine Version der Rechenvorschrift bestätigt
wurden, und dem Fingerabdruck ihres Codes. Weicht ein Ergebnis davon ab, ist das kein
Fehler des Tests: Es braucht eine neue Version und eine neue Bestätigung. Dasselbe gilt,
wenn sich nur der Code ändert, auch ohne anderes Ergebnis. Kommentare, Docstrings und
Formatierung zählen nicht (herkunft.fingerabdruck).

  uv run pruefdateien ORDNER                 vergleicht und meldet Abweichungen
  uv run pruefdateien ORDNER --bestaetigen   schreibt erwartet.json für die aktuelle Version
"""

import argparse
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from pruefdaten_fachlogik import VERSION, Feld
from pruefdaten_fachlogik.auswertung import Ergebnis, auswerten
from pruefdaten_fachlogik.herkunft import fingerabdruck, quelltext
from pruefdaten_fachlogik.rechnungen import MODULE, rechnungen

ERWARTET = "erwartet.json"
GENAUIGKEIT = 1e-9


def lade(pfad: Path) -> tuple[dict[str, Feld], float]:
    with np.load(pfad) as inhalt:
        signale = {name: inhalt[name] for name in inhalt.files if name != "abtastrate_hz"}
        return signale, float(inhalt["abtastrate_hz"])


def als_tabelle(ergebnis: Ergebnis) -> dict[str, Any]:
    """Das Ergebnis in einer Form, die sich als JSON speichern und lesen lässt."""
    return {
        "grund": {signal: asdict(werte) for signal, werte in sorted(ergebnis.grund.items())},
        "zusatz": {f"{s}/{art}": wert for (s, art), wert in sorted(ergebnis.zusatz.items())},
        "regelguete": {name: asdict(w) for name, w in sorted(ergebnis.regelguete.items())},
        "kollektiv": {
            signal: {
                "ausserhalb": k.ausserhalb,
                # je belegtem Feld: Nummer der Klasse von, Nummer der Klasse nach, Anzahl
                "klassen": [
                    [int(i), int(j), int(k.anzahl[i, j])] for i, j in np.argwhere(k.anzahl)
                ],
            }
            for signal, k in sorted(ergebnis.kollektiv.items())
        },
        "datei": asdict(ergebnis.datei),
    }


def berechne(ordner: Path) -> dict[str, Any]:
    return {pfad.stem: als_tabelle(auswerten(*lade(pfad))) for pfad in sorted(ordner.glob("*.npz"))}


def _abweichungen(erwartet: Any, berechnet: Any, wo: str) -> list[str]:
    if isinstance(erwartet, dict) and isinstance(berechnet, dict):
        if erwartet.keys() != berechnet.keys():
            return [f"{wo}: Kennwerte {sorted(erwartet)} erwartet, {sorted(berechnet)} berechnet"]
        return [m for k in erwartet for m in _abweichungen(erwartet[k], berechnet[k], f"{wo}/{k}")]
    if isinstance(erwartet, float) and isinstance(berechnet, float):
        gleich = math.isclose(erwartet, berechnet, rel_tol=GENAUIGKEIT, abs_tol=GENAUIGKEIT)
    else:
        gleich = erwartet == berechnet
    return [] if gleich else [f"{wo}: {erwartet} erwartet, {berechnet} berechnet"]


def pruefe(ordner: Path) -> list[str]:
    """Abweichungen zwischen den bestätigten und den berechneten Kennwerten."""
    erwartet = json.loads((ordner / ERWARTET).read_text(encoding="utf-8"))
    if erwartet["version"] != VERSION:
        return [
            f"Die Prüfdateien sind für Version {erwartet['version']} bestätigt, "
            f"die Rechenvorschrift hat Version {VERSION}"
        ]
    meldungen = []
    if erwartet.get("quelltext_sha256") != fingerabdruck(quelltext()):
        meldungen.append(
            f"Der Code der Rechenvorschrift hat sich geändert, die Version {VERSION} nicht"
        )
    meldungen += _module_ohne_neue_nummer(erwartet)
    # Über JSON, damit beide Seiten dieselben Typen haben
    berechnet = json.loads(json.dumps(berechne(ordner)))
    return meldungen + _abweichungen(erwartet["dateien"], berechnet, "")


def _module() -> dict[str, dict[str, int | str]]:
    dateien = quelltext()
    return {
        name: {"nummer": nummer, "sha256": fingerabdruck({name: dateien[name]})}
        for name, nummer in MODULE.items()
    }


def _module_ohne_neue_nummer(erwartet: dict[str, Any]) -> list[str]:
    vorher = erwartet.get("module", {})
    return [
        f"{name} hat sich geändert, seine Nummer in rechnungen.py nicht"
        for name, jetzt in _module().items()
        if name in vorher
        and vorher[name]["sha256"] != jetzt["sha256"]
        and vorher[name]["nummer"] == jetzt["nummer"]
    ]


def _rechnung_zu(teil: str, name: str) -> str:
    """Welche Rechnung einen Eintrag der Tabelle bestimmt."""
    if teil in {"regelguete", "kollektiv"}:
        return f"{teil}/{name}"
    if name in {"leistung", "arbeit_j"}:
        return "leistung"
    if name == "anzahl_schwingspiele":
        return "kollektiv/kraft_ist"
    if name == "steifigkeit_n_je_mm":
        return "steifigkeit"
    return "hauptfrequenz" if teil == "zusatz" else "grundkennwerte"


def _werte_ohne_neue_kennung(erwartet: dict[str, Any], berechnet: dict[str, Any]) -> list[str]:
    """Andere Werte bei gleicher Kennung: Die Plattform rechnete ältere Dateien nicht nach."""
    vorher = erwartet.get("rechnungen", {})
    gleich = {r.name for r in rechnungen() if vorher.get(r.name) == r.kennung}
    meldungen = []
    for datei in sorted(erwartet["dateien"].keys() & berechnet.keys()):
        alt, neu = erwartet["dateien"][datei], berechnet[datei]
        for teil in alt.keys() & neu.keys():
            for name in sorted(alt[teil].keys() | neu[teil].keys()):
                wo = f"/{datei}/{teil}/{name}"
                rechnung = _rechnung_zu(teil, name)
                if rechnung in gleich and _abweichungen(
                    alt[teil].get(name), neu[teil].get(name), wo
                ):
                    meldungen.append(f"{wo}: anderer Wert, die Kennung von {rechnung} ist gleich")
    return meldungen


class NichtBestaetigt(ValueError):
    """Etwas rechnet anders, ohne dass es in rechnungen.py steht."""


def bestaetige(ordner: Path, durch: str) -> None:
    berechnet = json.loads(json.dumps(berechne(ordner)))
    if (ordner / ERWARTET).exists():
        erwartet = json.loads((ordner / ERWARTET).read_text(encoding="utf-8"))
        meldungen = _module_ohne_neue_nummer(erwartet)
        meldungen += _werte_ohne_neue_kennung(erwartet, berechnet)
        if meldungen:
            raise NichtBestaetigt("\n".join(meldungen))
    inhalt = {
        "version": VERSION,
        "quelltext_sha256": fingerabdruck(quelltext()),
        "module": _module(),
        "rechnungen": {r.name: r.kennung for r in rechnungen()},
        "bestaetigt_durch": durch,
        "dateien": berechnet,
    }
    text = json.dumps(inhalt, indent=1, ensure_ascii=False)
    (ordner / ERWARTET).write_text(text + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Prüfdateien gegen die Rechenvorschrift prüfen.")
    ap.add_argument("ordner", type=Path)
    ap.add_argument("--bestaetigen", metavar="WER", help="Kennwerte als bestätigt festschreiben")
    a = ap.parse_args()
    if a.bestaetigen:
        try:
            bestaetige(a.ordner, a.bestaetigen)
        except NichtBestaetigt as fehler:
            print(fehler)
            print("Die Nummer des Moduls oder die Fassung der Klassen erhöhen (rechnungen.py).")
            sys.exit(1)
        print(f"{a.ordner / ERWARTET} für Version {VERSION} geschrieben")
        return
    meldungen = pruefe(a.ordner)
    for meldung in meldungen:
        print(meldung)
    if meldungen:
        print(
            "Eine Änderung an der Rechenvorschrift braucht eine neue Version "
            "(fachlogik/pyproject.toml) und eine neue Bestätigung."
        )
        sys.exit(1)
    print(f"Alle Prüfdateien stimmen mit Version {VERSION} überein")
