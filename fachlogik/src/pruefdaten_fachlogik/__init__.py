"""Rechenvorschriften für Kennwerte.

Das Paket rechnet nur. Es liest keine Dateien, kennt keine Datenbank und hängt allein von
numpy ab. VERSION wird mit jedem Kennwert gespeichert.
"""

from importlib.metadata import version

VERSION = version("pruefdaten-fachlogik")
