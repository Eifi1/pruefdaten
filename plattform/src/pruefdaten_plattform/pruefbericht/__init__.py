"""Prüfbericht zu einem Dauerlauf, als PDF.

  daten    sammelt, was der Bericht zeigt: nur Kennwerte freigegebener Rechenvorschriften
  setzen   macht aus Daten und Vorlage ein PDF, mit LuaLaTeX
  anhang   die Kennwerte als CSV, sie stecken im PDF
  vergleich  was sich seit der letzten freigegebenen Fassung geändert hat
  ablage   Fassungen erstellen, freigeben und finden

Nicht zu verwechseln mit den Berichten des Übergabedienstes (rueckweg.py): Die melden, was
auf dem Messrechner geschah.
"""
