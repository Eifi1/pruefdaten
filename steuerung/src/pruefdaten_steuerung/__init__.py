"""Steuerung: stösst die Arbeit der Plattform an und zeichnet jeden Lauf auf.

  Sensor      eingegangene Dateien finden und je Datei einen Lauf starten
  Sensor      nach der Freigabe einer Rechenvorschrift die älteren Dateien nachrechnen
  Zeitplan    Abgleich zwischen Speicher und Buchführung, alle 15 Minuten
  Auftrag     Neuberechnung in einem Lauf, von Hand gestartet

Die Steuerung entscheidet nichts über eine Datei. Der Status steht in der Buchführung, und
was zu tun ist, liest die Steuerung dort. Fällt sie aus, geht nichts verloren: Die Dateien
warten als «eingegangen».
"""
