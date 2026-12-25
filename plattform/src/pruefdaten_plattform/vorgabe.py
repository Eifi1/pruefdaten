"""Vorgabe für das Mitlesen auf dem Messrechner: welche Kanäle Soll und Ist sind.

Der Übergabedienst rechnet die Regelgüte eines Lastzyklus schon, während er geschrieben
wird. Welche Kanäle der Datei dafür zählen, weiss nur die Plattform: aus den Regeln des
Messprogramms und den Regelkreisen der Fachlogik. Sie legt es je Prüfstand in den Speicher,
sobald sie das Messprogramm eines Prüfstands erkannt hat, und erneuert es nur, wenn es sich
ändert. Die Grenzen prüft die Plattform selbst, der Messrechner liefert nur die Werte.
"""

import json
import logging

from pruefdaten_fachlogik.verzeichnis import REGELKREISE
from pruefdaten_plattform import schluessel_vorgabe
from pruefdaten_plattform.regeln import Programm
from pruefdaten_plattform.speicher import Speicher

log = logging.getLogger(__name__)


def vorgabe(pruefstand: str, programm: Programm) -> bytes | None:
    """Die Vorgabe für einen Prüfstand mit dieser Regel. None ohne Regelkreis darin.

    Die Regel ist die, wie sie an diesem Prüfstand gilt, mit seinen Ausnahmen.
    """
    messprogramm = programm.name
    kanal_von = {signal: kanal for kanal, signal in programm.kanaele.items()}
    kreise = [
        {"name": k.name, "soll": kanal_von[k.soll_signal], "ist": kanal_von[k.ist_signal]}
        for k in REGELKREISE
        if k.soll_signal in kanal_von and k.ist_signal in kanal_von
    ]
    if not kreise:
        return None
    inhalt = {
        "pruefstand": pruefstand,
        "messprogramm": messprogramm,
        "gruppe": programm.gruppe,
        "regelkreise": kreise,
    }
    return json.dumps(inhalt, ensure_ascii=False, indent=1).encode()


def lege_vorgabe_ab(speicher: Speicher, pruefstand: str, programm: Programm) -> None:
    """Schreibt die Vorgabe, wenn sie sich geändert hat. Ein Fehler hält nichts auf: Ohne
    Vorgabe fehlt nur die Regelgüte während der Messung."""
    neu = vorgabe(pruefstand, programm)
    if neu is None:
        return
    try:
        if speicher.lies(schluessel_vorgabe(pruefstand)) != neu:
            speicher.schreibe(schluessel_vorgabe(pruefstand), neu)
    except Exception:
        log.warning("Vorgabe für %s nicht abgelegt", pruefstand, exc_info=True)
