"""Rechenvorschriften für Kennwerte.

Das Paket rechnet nur. Es bekommt Zahlenreihen und gibt Kennwerte zurück. Es liest keine
Dateien, kennt keine Datenbank und hängt allein von numpy ab.

VERSION ist die Version der Rechenvorschrift und wird mit jedem Kennwert gespeichert.
Ändert sich ein Ergebnis, braucht es eine neue Version und eine neue Bestätigung der
Prüfdateien.
"""

from importlib.metadata import version

import numpy as np
import numpy.typing as npt

type Feld = npt.NDArray[np.floating]

VERSION = version("pruefdaten-fachlogik")
