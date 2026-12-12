"""Prüfdateien: gespeicherte Signale mit bestätigten Kennwerten.

Eine Prüfdatei ist eine .npz-Datei mit den Signalen und der Abtastrate. Daneben liegt
erwartet.json mit den Kennwerten, die für eine Version der Rechenvorschrift bestätigt
wurden. Weicht ein Ergebnis davon ab, ist das kein Fehler des Tests: Es braucht eine neue
Version und eine neue Bestätigung.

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
                # je belegter Klasse: Nummer der Schwingbreite, Nummer des Mittelwerts, Anzahl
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
    # Über JSON, damit beide Seiten dieselben Typen haben
    berechnet = json.loads(json.dumps(berechne(ordner)))
    return _abweichungen(erwartet["dateien"], berechnet, "")


def bestaetige(ordner: Path, durch: str) -> None:
    inhalt = {"version": VERSION, "bestaetigt_durch": durch, "dateien": berechne(ordner)}
    text = json.dumps(inhalt, indent=1, ensure_ascii=False)
    (ordner / ERWARTET).write_text(text + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Prüfdateien gegen die Rechenvorschrift prüfen.")
    ap.add_argument("ordner", type=Path)
    ap.add_argument("--bestaetigen", metavar="WER", help="Kennwerte als bestätigt festschreiben")
    a = ap.parse_args()
    if a.bestaetigen:
        bestaetige(a.ordner, a.bestaetigen)
        print(f"{a.ordner / ERWARTET} für Version {VERSION} geschrieben")
        return
    meldungen = pruefe(a.ordner)
    for meldung in meldungen:
        print(meldung)
    if meldungen:
        print("Ein geändertes Ergebnis braucht eine neue Version und eine neue Bestätigung.")
        sys.exit(1)
    print(f"Alle Prüfdateien stimmen mit Version {VERSION} überein")
