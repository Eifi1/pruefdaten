"""Verbuchen, Klassifizieren und Auswerten von Messdateien.

Der Weg einer Datei durch die Plattform:

  verbuchen     Was im Objektspeicher liegt, steht in der Buchführung. Danach geht die
                Quittung an den Messrechner.
  untersuchen   Datei öffnen, Messprogramm erkennen, Signale vereinheitlichen, Kennwerte
                und Vorschau rechnen. Ohne Datenbank.
  verarbeiten   Das Ergebnis in einem Schritt in die Datenbank schreiben: Status «geprüft»
                mit Kennwerten oder Quarantäne mit Grund.

Ablage im Speicher. Bis auf die Vorschau ist sie die Abmachung mit dem Übergabedienst,
der auf dem Messrechner läuft und dieses Paket nicht kennt.

  rohdaten/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Datei>   die Messdateien
  quittung/<Schlüssel der Messdatei>/<SHA-256>.json    nach dem Verbuchen
  vorschau/<Schlüssel der Messdatei>/<Fassung>.json    Hüllkurven je Kanal
  meldungen/<Prüfstand>/<Datei>.json                   liegen gebliebene vorläufige Dateien
  entscheide/<Prüfstand>/<Datei>.json                  was das Labor dazu entschieden hat
  lebenszeichen/<Prüfstand>.json                       letzter Durchlauf des Übergabedienstes
  berichte/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Zeit>.json  was ein Durchlauf abgeholt und
                                                       gelöscht hat
  vorgaben/<Prüfstand>.json                            welche Kanäle Soll und Ist sind, für
                                                       die Regelgüte während der Messung
  pruefberichte/<Versuch>/<Fassung>/…                  Prüfberichte: daten.json, bericht.tex,
                                                       entwurf.pdf, nach der Freigabe bericht.pdf
"""

import re

ROHDATEN = "rohdaten"
QUITTUNG = "quittung"
VORSCHAU = "vorschau"
MELDUNGEN = "meldungen"
ENTSCHEIDE = "entscheide"
UEBERGEBEN, VERWERFEN = "uebergeben", "verwerfen"
# Merkmal am Objekt einer Messdatei, deren Lauf abgebrochen ist
ABGEBROCHEN = "abgebrochen"
# Merkmal an jeder Messdatei: seit wann sie fertig auf dem Messrechner lag
FERTIG_SEIT = "fertig-seit"
LEBENSZEICHEN = "lebenszeichen"
BERICHTE = "berichte"
VORGABEN = "vorgaben"
PRUEFBERICHTE = "pruefberichte"
PRUEFSTAND_UNBEKANNT = "unbekannt"

_AUFBAU = re.compile(rf"{ROHDATEN}/(?P<pruefstand>[^/]+)/\d{{4}}/\d{{2}}/\d{{2}}/[^/]+")


def schluessel_quittung(schluessel: str, sha256: str) -> str:
    return f"{QUITTUNG}/{schluessel}/{sha256}.json"


def schluessel_meldung(pruefstand: str, datei: str) -> str:
    return f"{MELDUNGEN}/{pruefstand}/{datei}.json"


def schluessel_entscheid(pruefstand: str, datei: str) -> str:
    return f"{ENTSCHEIDE}/{pruefstand}/{datei}.json"


def schluessel_vorschau(schluessel: str, fassung: int) -> str:
    return f"{VORSCHAU}/{schluessel}/{fassung}.json"


def dateiname(schluessel: str) -> str:
    """Wie die Datei heisst, ohne Prüfstand und Datum aus dem Schlüssel."""
    return schluessel.rpartition("/")[2]


def pruefstand_aus(schluessel: str) -> str | None:
    """Der Prüfstand aus dem Schlüssel oder None, wenn der Schlüssel anders aufgebaut ist."""
    treffer = _AUFBAU.fullmatch(schluessel)
    return treffer["pruefstand"] if treffer else None


def schluessel_vorgabe(pruefstand: str) -> str:
    return f"{VORGABEN}/{pruefstand}.json"


def schluessel_pruefbericht(versuch_id: int, nummer: int, teil: str) -> str:
    return f"{PRUEFBERICHTE}/{versuch_id}/{nummer}/{teil}"


def schluessel_vergleichsbericht(vergleich_id: int, nummer: int, teil: str) -> str:
    return f"{PRUEFBERICHTE}/vergleich-{vergleich_id}/{nummer}/{teil}"
