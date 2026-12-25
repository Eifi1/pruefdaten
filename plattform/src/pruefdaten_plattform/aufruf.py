"""Die Plattform von der Befehlszeile.

plattform eingang                 Dienst starten, der die Meldungen des Speichers annimmt
plattform abgleich                Speicher und Buchführung vergleichen und ausgleichen
plattform verarbeiten             alle eingegangenen Dateien klassifizieren und auswerten
plattform freigeben VERSION --wer NAME
plattform neuberechnen            geprüfte Dateien mit der installierten Version nachrechnen
plattform stand                   Dateien je Status, Versionen der Rechenvorschrift
"""

import argparse
import functools

import uvicorn

from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import ROHDATEN, einstellung
from pruefdaten_plattform.eingang import anwendung
from pruefdaten_plattform.freigabe import gib_frei, versionen
from pruefdaten_plattform.nachrechnen import veraltete
from pruefdaten_plattform.verarbeiten import Lauf, offene, verarbeite_alle
from pruefdaten_plattform.verbuchen import abgleich, stand, verbuche


def _berichte(lauf: Lauf) -> None:
    print(f"{len(lauf.geprueft)} geprüft, {len(lauf.quarantaene)} in Quarantäne")
    for datei, grund in lauf.quarantaene.items():
        print(f"  Quarantäne, Datei {datei}: {grund}")
    for datei in lauf.ueberholt:
        print(f"  Datei {datei}: Nachlieferung während der Auswertung, kommt beim nächsten Lauf")
    for datei, fehler in lauf.fehler.items():
        print(f"  Fehler, Datei {datei}: {fehler}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Verbuchen, Klassifizieren und Auswerten.")
    befehle = ap.add_subparsers(dest="befehl", required=True)

    p = befehle.add_parser("eingang", help="Meldungen des Speichers annehmen")
    p.add_argument("--adresse", default="127.0.0.1", help="lauscht auf dieser Adresse")
    p.add_argument("--port", type=int, default=9020)

    p = befehle.add_parser("abgleich", help="Speicher und Buchführung ausgleichen")
    p.add_argument("--vorsatz", default=f"{ROHDATEN}/", help="nur Schlüssel mit diesem Vorsatz")

    p = befehle.add_parser("verarbeiten", help="eingegangene Dateien auswerten")
    p.add_argument("--auch-quarantaene", action="store_true", help="Quarantäne erneut versuchen")

    p = befehle.add_parser("freigeben", help="eine Version der Rechenvorschrift freigeben")
    p.add_argument("version")
    p.add_argument("--wer", required=True, help="wer die Freigabe verantwortet")
    p.add_argument("--bemerkung")

    befehle.add_parser("neuberechnen", help=f"mit Version {VERSION} nachrechnen")
    befehle.add_parser("stand", help="Übersicht")
    a = ap.parse_args()

    sitzungen = einstellung.sitzungen()
    if a.befehl == "freigeben":
        neu = gib_frei(sitzungen, a.version, a.wer, bemerkung=a.bemerkung)
        print(f"Version {a.version} {'ist freigegeben' if neu else 'war schon freigegeben'}")
    elif a.befehl == "stand":
        for status, anzahl in sorted(stand(sitzungen).items()):
            print(f"{anzahl:6d}  {status}")
        for v in versionen(sitzungen):
            frei = (
                f"freigegeben am {v.freigegeben_am.astimezone():%d.%m.%Y} von {v.freigegeben_von}"
                if v.freigegeben_am
                else "nicht freigegeben"
            )
            print(f"Version {v.version}: {frei}{'  (installiert)' if v.version == VERSION else ''}")
    else:
        speicher = einstellung.speicher()
        if a.befehl == "eingang":
            verbuchen = functools.partial(verbuche, sitzungen, speicher)
            uvicorn.run(anwendung(einstellung.bucket(), verbuchen), host=a.adresse, port=a.port)
        elif a.befehl == "abgleich":
            bericht = abgleich(sitzungen, speicher, vorsatz=a.vorsatz)
            print(
                f"{len(bericht.nachverbucht)} nachverbucht, "
                f"{len(bericht.nachquittiert)} nachquittiert, "
                f"{len(bericht.fehlt_im_speicher)} fehlen im Speicher, "
                f"{len(bericht.wieder_da)} wieder da"
            )
            for schluessel in bericht.fehlt_im_speicher:
                print(f"  fehlt im Speicher: {schluessel}")
        elif a.befehl == "verarbeiten":
            dateien = offene(sitzungen, auch_quarantaene=a.auch_quarantaene)
            _berichte(verarbeite_alle(sitzungen, speicher, dateien))
        else:
            _berichte(verarbeite_alle(sitzungen, speicher, veraltete(sitzungen)))
