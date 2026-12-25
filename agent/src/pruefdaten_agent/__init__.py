"""Übergabedienst auf dem Messrechner.

Er bringt fertige Messdateien mit Prüfsumme in den Objektspeicher und löscht lokal erst,
wenn die Buchführung die Übergabe quittiert hat. Er spricht nur mit dem Objektspeicher und
hängt von keinem anderen Paket des Projekts ab.

Ablage im Speicher:

  rohdaten/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Datei>   die Messdateien
  quittung/<Schlüssel der Messdatei>/<SHA-256>.json    schreibt die Plattform nach dem Verbuchen
  meldungen/<Prüfstand>/<Datei>.json                   liegen gebliebene vorläufige Dateien
  entscheide/<Prüfstand>/<Datei>.json                  was das Labor dazu entschieden hat
  lebenszeichen/<Prüfstand>.json                       letzter Durchlauf des Dienstes
  berichte/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Zeit>.json  was ein Durchlauf abgeholt und
                                                       gelöscht hat, für die Buchführung
  vorgaben/<Prüfstand>.json                            schreibt die Plattform: welche Kanäle
                                                       Soll und Ist sind, zum Mitlesen
"""

from datetime import UTC, datetime

ROHDATEN = "rohdaten"
QUITTUNG = "quittung"
MELDUNGEN = "meldungen"
ENTSCHEIDE = "entscheide"
UEBERGEBEN, VERWERFEN = "uebergeben", "verwerfen"
# Merkmal am Objekt einer Messdatei, deren Lauf abgebrochen ist
ABGEBROCHEN = "abgebrochen"
# Merkmal an jeder Messdatei: seit wann sie fertig auf dem Messrechner lag, in UTC
FERTIG_SEIT = "fertig-seit"
LEBENSZEICHEN = "lebenszeichen"
BERICHTE = "berichte"
VORGABEN = "vorgaben"
VORLAEUFIG = ".tmp"


def schluessel_quittung(schluessel: str, sha256: str) -> str:
    return f"{QUITTUNG}/{schluessel}/{sha256}.json"


def schluessel_meldung(pruefstand: str, datei: str) -> str:
    return f"{MELDUNGEN}/{pruefstand}/{datei}.json"


def schluessel_entscheid(pruefstand: str, datei: str) -> str:
    return f"{ENTSCHEIDE}/{pruefstand}/{datei}.json"


def schluessel_bericht(pruefstand: str, zeit: datetime) -> str:
    """Nach der Zeit des Durchlaufs in UTC: So stehen die Berichte in ihrer Reihenfolge."""
    return f"{BERICHTE}/{pruefstand}/{zeit.astimezone(UTC):%Y/%m/%d/%H%M%S%f}.json"


def schluessel_vorgabe(pruefstand: str) -> str:
    return f"{VORGABEN}/{pruefstand}.json"
