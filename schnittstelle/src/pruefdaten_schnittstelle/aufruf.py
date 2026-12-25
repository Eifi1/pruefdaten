"""Startet die Schnittstelle oder gibt ihre Beschreibung aus.

  schnittstelle                 Dienst starten
  schnittstelle --neuladen      Dienst starten und bei jeder Änderung am Code neu starten
  schnittstelle --beschreibung  OpenAPI als JSON ausgeben, ohne Datenbank und Speicher

Einstellungen aus der Umgebung: wie bei der Plattform, dazu die Anmeldung. Entweder ein
Anmeldedienst (SCHNITTSTELLE_OIDC_…, siehe oidc.py) oder in der lokalen Entwicklung die
erfundenen Personen (SCHNITTSTELLE_ZUGAENGE und SCHNITTSTELLE_PERSONENWECHSEL, siehe lokal.py).
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI

from pruefdaten_datenbank.verbindung import adresse
from pruefdaten_plattform import einstellung
from pruefdaten_schnittstelle import lokal, oidc
from pruefdaten_schnittstelle.anwendung import anwendung, beschreibung
from pruefdaten_schnittstelle.zugang import Verfahren


def beschreibung_ohne_umgebung() -> dict[str, Any]:
    """Für die Beschreibung braucht es die Wege, aber weder Datenbank noch Speicher."""
    return beschreibung(anwendung(None, None, "", lokal.verfahren({})))  # type: ignore[arg-type]


class _StroemeBeendet(logging.Filter):
    """Macht aus uvicorns Fehler beim Anhalten eine Auskunft.

    Beim Anhalten oder Neuladen wartet uvicorn ABSCHLUSS_S auf offene Anfragen und bricht
    sie dann ab, mit einer Meldung als Fehler. Offen sind dann fast immer die Live-Ströme der
    Oberfläche, die nie von selbst enden. Sie verbinden danach neu: Das ist kein Fehler.
    """

    ABBRUCH = "Cancel %s running task(s), timeout graceful shutdown exceeded"

    def filter(self, record: logging.LogRecord) -> bool:
        if record.msg == self.ABBRUCH:
            record.levelno, record.levelname = logging.INFO, "INFO"
            record.msg = "%s offene Anfrage(n) beendet, meist Live-Ströme der Oberfläche"
        return True


def verfahren() -> Verfahren:
    """Wie man sich anmeldet. Genau eines muss eingestellt sein."""
    zugaenge = os.environ.get(lokal.EINSTELLUNG)
    mit_dienst = os.environ.get(f"{oidc.VORSATZ}AUSSTELLER")
    if mit_dienst and zugaenge:
        raise SystemExit("Entweder ein Anmeldedienst oder erfundene Personen, nicht beides")
    if mit_dienst:
        return oidc.verfahren(oidc.einstellung_aus(os.environ))
    if not zugaenge:
        raise SystemExit(
            f"Keine Anmeldung eingestellt: {oidc.VORSATZ}AUSSTELLER oder {lokal.EINSTELLUNG}"
        )
    lokal.pruefe_ob_lokal(adresse(), os.environ.get(lokal.SCHALTER))
    return lokal.verfahren(lokal.personen_aus(zugaenge))


def aus_der_umgebung() -> FastAPI:
    """Die Anwendung mit Datenbank, Speicher und Anmeldung aus der Umgebung."""
    # Hier und nicht in main(): uvicorn richtet die Ausgabe erst danach ein
    logging.getLogger("uvicorn.error").addFilter(_StroemeBeendet())
    return anwendung(
        einstellung.sitzungen(), einstellung.speicher(), einstellung.bucket(), verfahren()
    )


def eigene_ordner() -> list[str]:
    """Die Ordner der eigenen Pakete, die die Schnittstelle lädt: Dort ändert sich der Code."""
    return sorted(
        {
            str(Path(modul.__file__).parent)
            for name, modul in list(sys.modules.items())
            if name.startswith("pruefdaten_") and "." not in name and modul.__file__
        }
    )


# Offene Ströme der Oberfläche (/api/aenderungen) enden nie von selbst. So lange wartet der
# Dienst beim Anhalten oder Neuladen auf sie, dann schliesst er sie. Die Oberfläche verbindet
# neu.
ABSCHLUSS_S = 2


def main() -> None:
    ap = argparse.ArgumentParser(description="Schnittstelle für die Oberfläche.")
    ap.add_argument("--adresse", default="127.0.0.1", help="lauscht auf dieser Adresse")
    ap.add_argument("--port", type=int, default=9020)
    ap.add_argument(
        "--neuladen", action="store_true", help="bei jeder Änderung am Code neu starten"
    )
    ap.add_argument("--beschreibung", action="store_true", help="OpenAPI ausgeben und enden")
    a = ap.parse_args()
    if a.beschreibung:
        print(
            json.dumps(beschreibung_ohne_umgebung(), ensure_ascii=False, indent=1, sort_keys=True)
        )
        return
    if a.neuladen:
        # Zum Neuladen braucht uvicorn den Weg zur Anwendung, nicht die Anwendung selbst
        uvicorn.run(
            "pruefdaten_schnittstelle.aufruf:aus_der_umgebung",
            factory=True,
            host=a.adresse,
            port=a.port,
            reload=True,
            reload_dirs=eigene_ordner(),
            timeout_graceful_shutdown=ABSCHLUSS_S,
        )
        return
    uvicorn.run(
        "pruefdaten_schnittstelle.aufruf:aus_der_umgebung",
        factory=True,
        host=a.adresse,
        port=a.port,
        timeout_graceful_shutdown=ABSCHLUSS_S,
    )
