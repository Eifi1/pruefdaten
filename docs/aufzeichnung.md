# Anforderungen an die Aufzeichnung

Was ein Programm auf dem Messrechner können muss, damit pruefdaten seine Dateien übernimmt.
Gedacht für den Fall, dass ein Prüfstand noch keine Aufzeichnung hat und eine gebaut wird.
Eine vorhandene Aufzeichnung braucht stattdessen eine Regel (`docs/erweitern.md`, «Ein
neues Messprogramm»).

Die Simulation schreibt so, wie es hier steht: `schreibe_lastzyklus` in
`simulation/src/pruefdaten_simulation/schreiber.py`, mit nptdms in rund 30 Zeilen.

## Regelung, Erfassung und Aufzeichnung trennen

| Aufgabe | Was zählt | Wo sie läuft |
|---|---|---|
| Regelung, z.B. 1–10 kHz | jeder Takt pünktlich, harte Echtzeit | Prüfstandsregler, SPS, FPGA oder Echtzeitrechner |
| Erfassung | gleichmässiger Abtasttakt | die Messkarte: ihr Takt und ihr Puffer |
| Aufzeichnung | im Mittel schnell genug, Puffer für Aussetzer | gewöhnlicher Windows- oder Linux-Rechner |

Ein Echtzeit-Betriebssystem braucht nur die Regelung. Die Aufzeichnung holt Blöcke aus dem
Puffer der Messkarte, etwa alle 100 ms, und hängt sie an die Datei. Stockt das
Betriebssystem kurz, warten die Werte im Puffer. Ihre Zeitpunkte kommen vom Takt der Karte,
nicht vom Rechner. Wer die Regelung selbst baut (z.B. Linux mit PREEMPT_RT), schreibt nie
in der Echtzeitschleife auf die Platte: Die Echtzeitseite legt Blöcke in einen Ringpuffer,
ein gewöhnlicher Prozess schreibt sie weg.

## Python, C oder C#

Die Menge ist selten das Problem:

| Beispiel | Rechnung | Datenrate |
|---|---|---|
| wie die Simulation | 1'000 Hz × 6 Kanäle × 8 Byte | 48 kB/s, rund 170 MB je Stunde |
| schwerer Fall | 50'000 Hz × 32 Kanäle × 4 Byte | 6,4 MB/s |

Python mit nptdms schreibt numpy-Blöcke fast ohne eigenen Aufwand, eine SSD ein Vielfaches
davon. Langsam wird es nur, wenn Wert für Wert statt in Blöcken geschrieben wird. C oder C#
braucht es eher, wenn der Treiber der Messkarte nur dafür zu haben ist, wenn die
Aufzeichnung in ein bestehendes Programm gehört, oder bei sehr vielen Kanälen mit sehr
hohen Raten. TDMS lässt sich auch dann schreiben: NI bietet eine C-Bibliothek dafür an, und
das Format ist offen beschrieben.

## Was die Datei erfüllen muss

1. **Eine Datei je Lastzyklus.** Sie entsteht unter `<name>.tdms.tmp` im Ordner, den der
   Übergabedienst beobachtet (mit Unterordnern, Muster `*.tdms`), und wird erst umbenannt,
   wenn sie fertig ist. Eine `.tmp`-Datei lädt er nie hoch.
2. **Erst auf die Platte, dann umbenennen.** Vor dem Umbenennen die Datei leeren und mit
   fsync auf die Platte zwingen (`os.fsync`, unter Windows `FlushFileBuffers`). Sonst kann
   nach einem Stromausfall eine Datei mit fertigem Namen unvollständig sein. Die Simulation
   lässt das weg, eine echte Aufzeichnung nicht.
3. **Im Dateikopf die Stammdaten** unter den Namen, die die Regel des Messprogramms kennt
   (Seite «Regeln», `plattform/src/pruefdaten_plattform/regeln.py`): Prüfstand, Auftrag,
   Projekt, Versuch, Prüfling, Lastzyklus, geplante Lastzyklen und Startzeit. Die
   geplanten Lastzyklen braucht die Profillaufüberwachung für Fortschritt und Ende.
4. **Kanäle mit festen Namen und ihrer Einheit.** Erkannt wird das Messprogramm an der
   Gruppe und den Pflichtkanälen. Die Einheit steht als Eigenschaft am Kanal, sonst gelten
   die des Verzeichnisses. Die Zeitachse ist ein eigener Kanal, oder sie steht als
   Waveform am Kraftkanal: `wf_increment` (Abstand der Werte), `wf_start_offset` und
   `wf_start_time`, die dann als Startzeit gilt.
5. **In Stücken schreiben,** etwa eines je Sekunde. Dann kann der Übergabedienst die
   Regelgüte schon während der Messung mitlesen, und nach einem Abbruch bleibt eine lesbare
   Teildatei. Zu kleine Stücke machen die Datei langsam lesbar: Jedes trägt einen eigenen
   Kopf.
6. **Lesen durch andere erlauben,** solange geschrieben wird. Unter Windows heisst das:
   die Datei mit `FILE_SHARE_READ` öffnen. Sonst kann der Übergabedienst nicht mitlesen.
   Ob ein vorhandenes Messprogramm das tut, ist je Programm zu prüfen.
7. **Nie auf das Netz warten.** Die Aufzeichnung schreibt nur auf die lokale Platte. Alles
   Weitere, Hochladen, Quittung, Löschen nach der Frist, macht der Übergabedienst.

## Was offen ist

Welche Messkarte ein Prüfstand hat, entscheidet über die Sprache: Gibt es ihren Treiber für
Python, reicht nptdms. Sonst schreibt die Aufzeichnung in der Sprache des Treibers, die
Anforderungen an die Datei bleiben dieselben.
