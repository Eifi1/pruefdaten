"""Start des Übergabedienstes von der Befehlszeile.

uebergabe uebergabe.toml            läuft dauernd
uebergabe uebergabe.toml --einmal   ein Durchlauf, zum Beispiel aus der Aufgabenplanung
"""

import argparse
import time
from pathlib import Path

from pruefdaten_agent.dienst import Bericht, Uebergabe
from pruefdaten_agent.einstellung import lade, zugang
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.speicher import S3Speicher


def zeile(bericht: Bericht) -> str:
    teile = [
        f"{len(bericht.hochgeladen)} hochgeladen",
        f"{len(bericht.uebergangen)} übergangen",
        f"{len(bericht.bestaetigt)} quittiert",
        f"{len(bericht.geloescht)} gelöscht",
        f"{len(bericht.gemeldet)} gemeldet",
        f"{len(bericht.entschieden)} Entscheide ausgeführt",
    ]
    fehler = "".join(f"\n  Fehler bei {name}: {text}" for name, text in bericht.fehler.items())
    return ", ".join(teile) + fehler


def main() -> None:
    ap = argparse.ArgumentParser(description="Übergabedienst für Messdateien.")
    ap.add_argument("einstellung", type=Path, help="TOML-Datei mit den Einstellungen")
    ap.add_argument("--einmal", action="store_true", help="nur ein Durchlauf")
    a = ap.parse_args()

    e = lade(a.einstellung)
    dienst = Uebergabe(e, S3Speicher(e.endpunkt, e.bucket, *zugang()), Journal(e.journal))
    while True:
        print(zeile(dienst.durchlauf()), flush=True)
        if a.einmal:
            return
        time.sleep(e.pause_s)
