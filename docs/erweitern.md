# Erweitern

Die häufigsten Änderungen und wo sie hingehören. Nach jeder gilt: `make pruefen`, und bei
Änderungen an Schema oder Weg einer Datei auch `make datenbanktests` und
`make umgebungstests`, beide bei laufender Entwicklung (`make entwicklung`).

## Ein neues Messprogramm

Eine Datei eines unbekannten Messprogramms landet in der Quarantäne mit dem Grund «Keine
Regel passt». Sie liegt sicher im Speicher.

Die Regeln stehen mit ihren Fassungen in der Datenbank (`buch.regel`), nicht im Code. Ein
neues Messprogramm braucht darum kein Ausrollen:

1. Seite «Regeln», «Was keine Regel kennt»: Die fremde Gruppe steht dort mit ihren Kanälen.
   «Regel vorschlagen» öffnet ein Formular mit Gruppe und Kanälen. Dazu kommen: das Signal
   je Kanal, die Pflichtkanäle, die Eigenschaften im Dateikopf (Prüfstand und Versuch sind
   nötig) und, falls die Datei Einheiten nennt, die Eigenschaft dafür (Rolle Prüfen oder
   Fachverantwortung).
2. «Vorschau an den letzten Dateien»: wie die geltenden Regeln und wie der Vorschlag die
   jüngsten betroffenen Dateien lesen, aus dem Aufbau, den jede Fassung bei ihrer
   Untersuchung festgehalten hat.
3. «Freigeben» (Rolle Fachverantwortung). Die Regel gilt sofort, die betroffenen Dateien,
   auch die in der Quarantäne, gehen noch einmal durch die Untersuchung.

Dasselbe gilt für eine geänderte Regel und für eine **Ausnahme** an einem Prüfstand: einen
anderen Kanalnamen, einen Kanal, der dort nicht zählt, oder eine feste Einheit für einen
Aufnehmer, der seine Einheit nicht in die Datei schreibt.

Was ein Vorschlag erfüllen muss, prüft die Plattform beim Speichern
(`plattform/…/regelpflege.py`): bekannte Signale, keines doppelt, mindestens ein
Pflichtkanal, Prüfstand und Versuch im Dateikopf, umrechenbare Einheiten, keine zweite
Regel mit gleicher Gruppe und gleichen Pflichtkanälen. Passen trotzdem zwei Regeln auf eine
Datei, geht sie in die Quarantäne: Welche gilt, entscheidet nie die Reihenfolge.

`GRUNDSTOCK` in `plattform/…/regeln.py` ist der Stand, mit dem jede Datenbank beginnt
(Migration 0016), und die Grundlage der Tests. Ein neues **Signal** dagegen braucht weiter
einen Eintrag im Verzeichnis der Fachlogik und damit eine neue Version der
Rechenvorschrift.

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
   `verzeichnis.py` eintragen. In `rechnungen.py` kommt die Rechnung dazu, mit Kennung und
   nötigen Signalen, ein neues Modul mit seiner Nummer.
3. **Version der Fachlogik erhöhen** (`fachlogik/pyproject.toml`) und die Prüfdateien neu
   bestätigen: `uv run pruefdateien fachlogik/tests/pruefdateien --bestaetigen "Wer"`.
4. Für eine breite Tabelle: Modell und Migration in `datenbank/` ergänzen, in
   `plattform/…/kennwerte.py` schreiben.
5. Ausrollen, an einer Datei alt und neu vergleichen, freigeben. Die Steuerung rechnet die
   älteren Dateien nach, die diese Signale enthalten.

## Eine Rechnung ändern

Wie ein neuer Kennwert ab Schritt 3. **Jede** Änderung am Code der rechnenden Dateien
(`fachlogik/…/herkunft.py`, `DATEIEN`) braucht eine neue Version, auch wenn kein Ergebnis
anders wird: Die Prüfdateien halten neben den Ergebnissen den Fingerabdruck des Codes fest,
und die Pipeline schlägt fehl, bis Version und Bestätigung nachgezogen sind. Grund: Die
Oberfläche zeigt je Version den Code, mit dem sie gerechnet hat. Kommentare, Docstrings und
Formatierung zählen nicht: Der Fingerabdruck entsteht aus dem Syntaxbaum. Die Codeansicht
zeigt dann den Text vom ersten Rechnen, neue Kommentare erscheinen mit der nächsten Version. Alte Werte bleiben in der
Datenbank und lassen sich an jeder Datei neben die neuen stellen.

Dazu steigt in `rechnungen.py` die Nummer des geänderten Moduls, bei anderen Klassen die
Fassung der Klassierung. Daran erkennt die Plattform, welche Dateien nachzurechnen sind.
Vergisst man es, lassen sich die Prüfdateien nicht bestätigen. Eine Lücke bleibt: Ändert sich
nur `auswertung.py` und keine Prüfdatei zeigt den Unterschied, fällt es nicht auf.

Eine neue Funktion, auf die die Oberfläche verweisen soll («So wird gerechnet»), kommt in
`_STELLEN` in `herkunft.py`.

## Neue Klassengrenzen

Nie die bestehenden ändern: Kollektive, die mit verschiedenen Grenzen gezählt sind, lassen
sich nicht addieren. In `verzeichnis.py` eine neue `Klassierung` mit höherer `fassung`
eintragen. Die Plattform bricht ab, wenn sich Grenzen ändern, ohne dass die Fassung steigt.

## Den Prüfbericht ändern

1. **Aussehen und Text:** `plattform/src/pruefdaten_plattform/pruefbericht/vorlagen/einzelbericht.tex.j2`.
   `<< wert >>` setzt einen Wert ein und maskiert ihn, `<% … %>` steuert. Was sich erst mit
   der Freigabe entscheidet, steht in `angaben.tex.j2`. Eine neue Seite beginnt mit
   `\seite{ziel}{Name}`: Der Name wird Überschrift, Lesezeichen, Eintrag im Inhalt und
   Seitenbezeichnung, `bericht.pdf#ziel` springt dorthin.
2. **Neue Werte:** in `daten.py` sammeln (`Berichtsdaten`). Hängt der Inhalt damit von etwas
   Neuem ab, gehört das auch in `Grundlage`, sonst bemerkt niemand eine Änderung daran.
3. Was eine neue Fassung mit der letzten freigegebenen vergleicht, steht in `vergleich.py`. Es
   liest deren abgelegte `daten.json`: Was dort neu dazukommt, fehlt in älteren Fassungen.
4. Die CSV im Anhang stehen in `anhang.py`, je Tabelle Kopf und Abfrage. Der Bericht ist
   PDF/A-3: Farben nur als RGB, alle Schriften eingebettet, keine Verweise auf fremde
   Dateien. `make umgebungstests` prüft das mit veraPDF, wenn Docker läuft.
5. `VORLAGE` in `setzen.py` erhöhen. Alte Berichte bleiben. Am Versuch lässt sich danach von
   Hand eine neue Fassung erstellen, von selbst entsteht keine.
6. `make umgebungstests` setzt Berichte mit echtem LuaLaTeX, auch mit Sonderzeichen.

Papier, Farben, benannte Seiten und Anhang stehen in `praeambel.tex.j2` und gelten auch für den
Vergleich mehrerer Läufe. Dessen Seiten stehen in `vergleichsbericht.tex.j2`, was verglichen
wird, in `laufvergleich/`: die Tabellen in `tabellen.py`, die Diagramme in `zeichnung.py`, die
Nummer der Vorlage in `satz.py`. Eine neue Messgrösse erscheint
dort von selbst, sobald sie im Prüfbericht ein Verlauf oder ein Kollektiv ist. Ob es eine
Auswertung auf Abruf oder ein abgelegter Bericht ist, entscheidet nur `angaben-vergleich.tex.j2`.
Fassungen und Freigabe beider Berichte stehen in `ablage.py`, die Weitergabe an Kunden in
`weitergabe.py`.

## Einen anderen Anmeldedienst anbinden

1. Beim Dienst die Oberfläche als öffentlichen Client eintragen: Authorization Code Flow mit PKCE,
   Rückkehr nach `https://…/anmeldung`, nach dem Abmelden `https://…/`.
2. Gruppen oder App-Rollen anlegen und dafür sorgen, dass sie im Zugriffstoken stehen.
3. `SCHNITTSTELLE_OIDC_…` setzen, siehe `schnittstelle/…/oidc.py`. Auf zwei Felder kommt es an:
   der Empfänger muss diese Schnittstelle sein, und das Kennungsfeld darf sich für eine Person nie
   ändern. Nicht der Benutzername und nicht die E-Mail. Aussteller und Schlüsseladresse brauchen
   https, sonst startet die Schnittstelle nicht.
4. Anmelden und auf «Mein Zugang» nachsehen, ob Kennung, Gruppen und Rollen stimmen.

Ein neues Feld, das festhält, wer etwas getan hat, bekommt immer eine zweite Spalte für die
Kennung (`handelnd.py`) und einen Eintrag in der Tabelle `QUELLEN` in `abfragen/handlungen.py`.

## Das Schema ändern

1. Modell in `datenbank/…/modelle/` ändern: `buch.py` für die Buchführung, `kennwerte.py` für
   das Sternschema. Feste Wertemengen wie der Status stehen einmal in `werte.py`. Daraus
   entstehen der Typ und die Bedingung in der Datenbank.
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

In der Oberfläche nennt eine Anfrage nur den Weg, wie er in der Beschreibung steht, und die
Angaben dazu. Welche es braucht und was zurückkommt, weiss der Typprüfer (`src/api/wege.ts`):

```ts
useAbfrage(lesen("/api/versuche/{versuch_id}/verlauf", { pfad: { versuch_id: 3 } }));
useAusloesen((id: number) => anfrage("post", "/api/dateien/{datei_id}/anstoss", { pfad: { datei_id: id } }));
```
