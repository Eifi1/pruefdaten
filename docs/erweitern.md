# Erweitern

Die häufigsten Änderungen und wo sie hingehören. Nach jeder gilt: `make pruefen`, und bei
Änderungen an Schema oder Weg einer Datei auch `make datenbanktests` und
`make umgebungstests`, beide bei laufender Entwicklung (`make entwicklung`).

## Ein neues Messprogramm

Eine Datei eines unbekannten Messprogramms landet in der Quarantäne mit dem Grund «Keine
Regel passt». Sie liegt sicher im Speicher.

1. In `plattform/…/regeln.py` einen Eintrag in `PROGRAMME` ergänzen: Gruppe, Zuordnung der
   Kanäle zu den einheitlichen Signalen, Pflichtkanäle, Eigenschaften der Stammdaten und,
   falls vorhanden, die Eigenschaft mit der Einheit. Es ist ein Eintrag, kein Code.
2. Einen Test in `plattform/tests/test_regeln.py` ergänzen.
3. Ausrollen und auf der Seite «Quarantäne» die wartenden Dateien erneut verarbeiten.

Die Seite «Regeln» zeigt danach, was installiert ist.

## Eine neue Einheit

In `plattform/…/einheiten.py` Faktor und Versatz zur Einheit des Verzeichnisses eintragen.
Eine Einheit, die fehlt, führt in die Quarantäne: Geraten wird nicht.

## Ein neuer Prüfstand

Nichts. Der Übergabedienst bekommt auf dem neuen Messrechner eine Einstellung mit dem
Namen des Prüfstands. Die erste Datei legt ihn in der Buchführung an.

## Ein neuer Kennwert

Zuerst die Frage, wohin er gehört:

| Der Kennwert | Tabelle | Braucht |
|---|---|---|
| ist neu, selten oder noch im Versuch | `fakt_kennwert_zusatz` (schmal) | einen Eintrag in `KENNWERTARTEN` |
| gehört zu jedem Kanal | `fakt_kennwert_kanal` (breit) | eine Migration mit neuer Spalte |
| ist eine Zahl je Messdatei aus mehreren Kanälen | `fakt_kennwert_datei` (breit) | eine Migration mit neuer Spalte |

Dann:

1. In `fachlogik/` die Rechnung als reine Funktion schreiben, mit Test an einem Signal,
   dessen Ergebnis sich von Hand nachrechnen lässt.
2. In `fachlogik/…/auswertung.py` aufrufen und, für die schmale Tabelle, in
   `verzeichnis.py` eintragen.
3. **Version der Fachlogik erhöhen** (`fachlogik/pyproject.toml`) und die Prüfdateien neu
   bestätigen: `uv run pruefdateien fachlogik/tests/pruefdateien --bestaetigen "Wer"`.
4. Für eine breite Tabelle: Modell und Migration in `datenbank/` ergänzen, in
   `plattform/…/kennwerte.py` schreiben.
5. Ausrollen, an einer Datei alt und neu vergleichen, freigeben. Die älteren Dateien
   rechnet die Steuerung nach.

## Eine Rechnung ändern

Wie ein neuer Kennwert ab Schritt 3. **Jede** Änderung am Code der rechnenden Dateien
(`fachlogik/…/herkunft.py`, `DATEIEN`) braucht eine neue Version, auch wenn kein Ergebnis
anders wird: Die Prüfdateien halten neben den Ergebnissen den Fingerabdruck des Codes fest,
und die Pipeline schlägt fehl, bis Version und Bestätigung nachgezogen sind. Grund: Die
Oberfläche zeigt je Version den Code, mit dem sie gerechnet hat. Kommentare, Docstrings und
Formatierung zählen nicht: Der Fingerabdruck entsteht aus dem Syntaxbaum. Die Codeansicht
zeigt dann den Text vom ersten Rechnen, neue Kommentare erscheinen mit der nächsten Version. Alte Werte bleiben in der
Datenbank und lassen sich an jeder Datei neben die neuen stellen.

Eine neue Funktion, auf die die Oberfläche verweisen soll («So wird gerechnet»), kommt in
`_STELLEN` in `herkunft.py`.

## Neue Klassengrenzen

Nie die bestehenden ändern: Kollektive, die mit verschiedenen Grenzen gezählt sind, lassen
sich nicht addieren. In `verzeichnis.py` eine neue `Klassierung` mit höherer `fassung`
eintragen. Die Plattform bricht ab, wenn sich Grenzen ändern, ohne dass die Fassung steigt.

## Das Schema ändern

1. Modell in `datenbank/…/modelle.py` ändern.
2. Eine neue Migration schreiben, mit `upgrade` und `downgrade`. Angewendete Migrationen
   werden nie geändert.
3. Umbauten in zwei Schritten: erst erweitern (neue Spalte, beide befüllen), in einer
   späteren Migration abbauen. So läuft die alte Fassung des Codes während des Ausrollens
   weiter.
4. `make datenbanktests` spielt jede Migration hin, zurück und wieder hin und vergleicht
   das Modell mit dem Ergebnis.

## Die Schnittstelle ändern

Nach jeder Änderung an Wegen oder Antworten: `make typen`. Das schreibt die Beschreibung
neu und erzeugt daraus die Typen der Oberfläche. Ein Test und die Pipeline prüfen, dass
beides zum Code passt. Passt die Oberfläche nicht mehr zur Antwort, scheitert ihr Bau.
