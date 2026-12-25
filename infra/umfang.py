"""Hält Dateien klein: Zeilen und Funktionen je Datei dürfen weniger werden, nie mehr.

  python -m infra.umfang                 prüfen, so auch in der Pipeline (make pruefen)
  python -m infra.umfang --nachfuehren   nach dem Verkleinern den neuen Stand festhalten

Für jede Datei gelten die Grenzen unten. Was beim Einführen schon darüber lag, steht mit
seinem Stand in infra/umfang.json und darf nicht weiter wachsen. Wird eine dieser Dateien
kleiner, gilt der kleinere Stand: Die Prüfung verlangt dann das Nachführen. Das Nachführen
senkt nur, es nimmt nie eine Datei neu auf und erhöht keinen Wert.

Bei Python zählen alle Funktionen und Methoden, bei TypeScript die mit einem Namen.
"""

import argparse
import ast
import json
import re
import subprocess
from pathlib import Path

GRENZEN = {"zeilen": 400, "funktionen": 25}
ABLAGE = Path("infra/umfang.json")

# Erzeugt, oder nach dem Anwenden nie mehr geändert
AUSGENOMMEN = ("oberflaeche/src/api/schema.d.ts", "datenbank/src/*/migrationen/versions/*")

# function name(…) und const name = (…) => …
_TS_FUNKTION = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\b\*?\s*\w+"
    r"|^\s*(?:export\s+)?const\s+\w+(?::[^=\n]+)?\s*=\s*(?:async\s*)?"
    r"(?:<[^>\n]*>\s*)?(?:\([^\n]*\)|\w+)\s*(?::[^=\n]+)?=>",
    re.M,
)

type Umfang = dict[str, int]


def miss(name: str, inhalt: str) -> Umfang:
    if name.endswith(".py"):
        funktionen = sum(
            isinstance(k, ast.FunctionDef | ast.AsyncFunctionDef)
            for k in ast.walk(ast.parse(inhalt))
        )
    else:
        funktionen = len(_TS_FUNKTION.findall(inhalt))
    return {"zeilen": len(inhalt.splitlines()), "funktionen": funktionen}


def dateien() -> dict[str, Umfang]:
    """Der Umfang jeder eigenen Datei, auch der noch nicht eingecheckten."""
    liste = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "*.py", "*.ts", "*.tsx"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return {
        name: miss(name, Path(name).read_text(encoding="utf-8"))
        for name in sorted(set(liste))
        if Path(name).is_file() and not any(Path(name).match(m) for m in AUSGENOMMEN)
    }


def pruefe(ist: dict[str, Umfang], festgehalten: dict[str, Umfang]) -> list[str]:
    """Was gegen die Grenzen oder den festgehaltenen Stand verstösst."""
    maengel = []
    for name, umfang in ist.items():
        for art, wert in umfang.items():
            stand = festgehalten.get(name, {}).get(art)
            if wert > (GRENZEN[art] if stand is None else stand):
                erlaubt = f"die Grenze ist {GRENZEN[art]}" if stand is None else f"bisher {stand}"
                maengel.append(f"{name}: {wert} {art.capitalize()}, {erlaubt}. Bitte aufteilen.")
    if nachgefuehrt(ist, festgehalten) != festgehalten and not maengel:
        maengel.append("Dateien sind kleiner geworden: make umfang-nachfuehren hält das fest.")
    return maengel


def nachgefuehrt(ist: dict[str, Umfang], festgehalten: dict[str, Umfang]) -> dict[str, Umfang]:
    """Der festgehaltene Stand, gesenkt auf das, was jetzt gilt. Nie höher, nie mehr Einträge."""
    neu = {}
    for name, umfang in festgehalten.items():
        offen = {
            art: min(stand, ist[name][art])
            for art, stand in umfang.items()
            if name in ist and ist[name][art] > GRENZEN[art]
        }
        if offen:
            neu[name] = offen
    return neu


def main() -> None:
    ap = argparse.ArgumentParser(description="Umfang der Dateien prüfen.")
    ap.add_argument("--nachfuehren", action="store_true", help="kleineren Stand festhalten")
    a = ap.parse_args()
    ist, festgehalten = dateien(), json.loads(ABLAGE.read_text(encoding="utf-8"))
    if a.nachfuehren:
        festgehalten = nachgefuehrt(ist, festgehalten)
        ABLAGE.write_text(json.dumps(festgehalten, indent=2) + "\n", encoding="utf-8")
    if maengel := pruefe(ist, festgehalten):
        raise SystemExit("\n".join(maengel))
    print(f"Umfang in Ordnung: {len(ist)} Dateien, davon {len(festgehalten)} noch zu gross")


if __name__ == "__main__":
    main()
