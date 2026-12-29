"""Das Schema als Modell. In die Datenbank kommt es nur über Migrationen.

Zwei Bereiche:

  buch       Buchführung der Messdateien, normalisiert. Hier wird laufend geschrieben
             und geändert: Jede Tatsache steht an genau einer Stelle.
  kennwerte  Sternschema für die Auswertung. Die Fakten zeigen direkt auf flache
             Dimensionen, damit eine Abfrage mit einem Schritt je Dimension auskommt.

Die Fakten zeigen auf künstliche Schlüssel, nie auf Namen. Die Dimensionen werden ohne
Historisierung geführt: Eine geänderte Eigenschaft wird überschrieben.
"""

from pruefdaten_datenbank.modelle.basis import BUCH, KENNWERTE, Basis
from pruefdaten_datenbank.modelle.buch import (
    Abgleichslauf,
    Bericht,
    Datei,
    Ereignis,
    Fassung,
    Grenze,
    Pruefbericht,
    Pruefstand,
    Regel,
    Untersuchung,
    Vergleich,
    Vergleichslauf,
    Versuch,
    VersuchAenderung,
    Weitergabe,
)
from pruefdaten_datenbank.modelle.fe import FeFeld, FeInkrement, FeIteration, FeRechnung, FeZustand
from pruefdaten_datenbank.modelle.kennwerte import (
    DimDatum,
    DimKanal,
    DimKennwertart,
    DimKlasse,
    DimMessdatei,
    DimPruefstand,
    DimRegelkreis,
    DimVersuch,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    FaktRegelguete,
    Rechenvorschrift,
)

__all__ = [
    "BUCH",
    "KENNWERTE",
    "Abgleichslauf",
    "Basis",
    "Bericht",
    "Datei",
    "DimDatum",
    "DimKanal",
    "DimKennwertart",
    "DimKlasse",
    "DimMessdatei",
    "DimPruefstand",
    "DimRegelkreis",
    "DimVersuch",
    "Ereignis",
    "FaktKennwertDatei",
    "FaktKennwertKanal",
    "FaktKennwertZusatz",
    "FaktKollektiv",
    "FaktRegelguete",
    "Fassung",
    "FeFeld",
    "FeInkrement",
    "FeIteration",
    "FeRechnung",
    "FeZustand",
    "Grenze",
    "Pruefbericht",
    "Pruefstand",
    "Rechenvorschrift",
    "Regel",
    "Untersuchung",
    "Vergleich",
    "Vergleichslauf",
    "Versuch",
    "VersuchAenderung",
    "Weitergabe",
]
