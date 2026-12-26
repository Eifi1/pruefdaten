"""Womit die Plattform arbeitet: die Buchführung und der Objektspeicher.

Was beides braucht, nimmt einen Zugriff. Was nur liest oder nur bucht, nimmt weiter, was es
wirklich braucht: Sitzungen, eine Sitzung oder den Speicher.
"""

from dataclasses import dataclass

from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.speicher import Speicher


@dataclass(frozen=True)
class Zugriff:
    sitzungen: Sitzungen
    speicher: Speicher
