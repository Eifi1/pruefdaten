"""Vergleich mehrerer Dauerläufe als PDF.

Auf Abruf ist er ein Arbeitsmittel: keine Freigabe, keine Fassungen, nichts wird abgelegt
(erstelle_vergleich). Als Bericht abgelegt hat er eine Kennung und Fassungen, das macht
ablage.py mit dem, was hier steht.

Der zuerst genannte Lauf ist der Bezug, gegen ihn stehen die Abweichungen. Gelesen wird
dasselbe wie für den Prüfbericht (daten.py), für alle Läufe aus einem Stand der Datenbank.

  laeufe      Auswahl, Daten und der Stand der Prüfberichte
  tabellen    die Läufe nebeneinander
  zeichnung   die Diagramme
  fassungen   was ein abgelegter Vergleich festhält, und was sich geändert hat
  satz        TeX und PDF
"""

from pruefdaten_plattform.pruefbericht.laufvergleich.fassungen import (
    inhalt_des_vergleichs,
    kennung,
    seit_der_letzten,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.laeufe import (
    HOECHSTENS,
    MINDESTENS,
    Lauf,
    fehlende_freigabe,
    grundlage_des_vergleichs,
    pruefe_auswahl,
    sammle_laeufe,
    stand_des_pruefberichts,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.satz import (
    VORLAGE,
    Vergleichsangaben,
    als_tex,
    anhang,
    erstelle_vergleich,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.tabellen import (
    Zeile,
    hinweise,
    kennwerte,
    kopfdaten,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.zeichnung import (
    diagramme,
)

__all__ = [
    "HOECHSTENS",
    "MINDESTENS",
    "VORLAGE",
    "Lauf",
    "Vergleichsangaben",
    "Zeile",
    "als_tex",
    "anhang",
    "diagramme",
    "erstelle_vergleich",
    "fehlende_freigabe",
    "grundlage_des_vergleichs",
    "hinweise",
    "inhalt_des_vergleichs",
    "kennung",
    "kennwerte",
    "kopfdaten",
    "pruefe_auswahl",
    "sammle_laeufe",
    "seit_der_letzten",
    "stand_des_pruefberichts",
]
