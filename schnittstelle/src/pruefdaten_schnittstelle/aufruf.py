"""Startet die Schnittstelle oder gibt ihre Beschreibung aus.

  schnittstelle                 Dienst starten
  schnittstelle --beschreibung  OpenAPI als JSON ausgeben, ohne Datenbank und Speicher

Einstellungen aus der Umgebung: wie bei der Plattform, dazu SCHNITTSTELLE_ZUGAENGE mit den
Personen und ihren Rollen.
"""

import argparse
import json
import os
from typing import Any

import uvicorn

from pruefdaten_plattform import einstellung
from pruefdaten_schnittstelle.anwendung import anwendung, beschreibung
from pruefdaten_schnittstelle.zugang import personen_aus


def beschreibung_ohne_umgebung() -> dict[str, Any]:
    """Für die Beschreibung braucht es die Wege, aber weder Datenbank noch Speicher."""
    return beschreibung(anwendung(None, None, "", {}))  # type: ignore[arg-type]


def main() -> None:
    ap = argparse.ArgumentParser(description="Schnittstelle für die Oberfläche.")
    ap.add_argument("--adresse", default="127.0.0.1", help="lauscht auf dieser Adresse")
    ap.add_argument("--port", type=int, default=9020)
    ap.add_argument("--beschreibung", action="store_true", help="OpenAPI ausgeben und enden")
    a = ap.parse_args()
    if a.beschreibung:
        print(
            json.dumps(beschreibung_ohne_umgebung(), ensure_ascii=False, indent=1, sort_keys=True)
        )
        return
    zugaenge = os.environ.get("SCHNITTSTELLE_ZUGAENGE")
    if not zugaenge:
        raise SystemExit("SCHNITTSTELLE_ZUGAENGE ist nicht gesetzt")
    app = anwendung(
        einstellung.sitzungen(),
        einstellung.speicher(),
        einstellung.bucket(),
        personen_aus(zugaenge),
    )
    uvicorn.run(app, host=a.adresse, port=a.port)
