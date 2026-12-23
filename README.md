# pruefdaten

Übungsprojekt: Messdateien von Prüfständen sicher ablegen und zu jeder Datei Kennwerte
berechnen, die sich über Prüfstände, Versuche und Zeit vergleichen lassen.
Alle Daten sind synthetisch und werden vom Projekt selbst erzeugt.

Das Projekt ist aus einem Lakehouse-Beispiel mit Spark und Iceberg entstanden. Dessen
Stand liegt unter dem Tag `lakehouse-uebung`.

## Weg einer Messdatei

```
Messrechner ──► Objektspeicher ──► Verbuchen ──► Klassifizieren ──► Auswerten ──► Kennwerte
schreibt .tmp,  mit Prüfsumme,     Buchführung   Regeln oder       mit Version    in der
benennt um      Fassungen          in der        Quarantäne        der Rechen-    Datenbank
                                   Datenbank                       vorschrift
```

Grundsätze:

- Eine Datei ist entweder ganz da oder gar nicht sichtbar.
- Gelöscht wird erst nach bestätigter Übergabe, und jede Löschung ist nachvollziehbar.
- Rohdaten werden nie verändert. Kennwerte werden neu berechnet, nicht korrigiert.
- Die Rechenvorschriften sind ein eigenes Paket mit eigener Version.

## Ausprobieren

Voraussetzungen: [uv](https://docs.astral.sh/uv/), Node, make und ein lokaler PostgreSQL 17
auf Port 5432 mit einer Rolle für das Projekt:

```bash
sudo -u postgres psql -c "CREATE ROLE pruefdaten LOGIN CREATEDB PASSWORD 'nur-lokal'"
sudo -u postgres createdb -O pruefdaten pruefdaten
```

Dann in einem eigenen Terminal, es läuft bis Ctrl+C:

```bash
make entwicklung   # alle Dienste als Prozesse, Oberfläche und Schnittstelle laden bei Änderungen neu
```

Beim ersten Start lädt es den Objektspeicher RustFS nach `.werkzeuge/` (gut 100 MB). In einem
zweiten Terminal:

```bash
uv run daten-erzeugen --stoerfall unbekannt             # drei Prüfstände schreiben je fünf Lastzyklen
for p in P1 P2 P3 P4; do                                # je Messrechner ein Übergabedienst
  sed "s/P1/$p/g" agent/uebergabe.beispiel.toml > /tmp/uebergabe-$p.toml
  uv run --env-file infra/lokal.env uebergabe /tmp/uebergabe-$p.toml --einmal
done
```

Danach http://localhost:8080 öffnen und oben in der Leiste zu Frieda wechseln. Nach einer
halben Minute sind 15 Dateien geprüft und eine steht in der Quarantäne. Unter
«Rechenvorschriften» die Version freigeben, dann zeigt «Versuche» den Verlauf der
Kennwerte über jeden Dauerlauf.

| Adresse | Was |
|---------|-----|
| http://localhost:8080 | die Oberfläche. Man ist gleich angemeldet und wechselt die Person oben über das Kolben-Symbol |
| http://localhost:3000 | Steuerung: jeder Lauf mit Protokoll |
| http://localhost:9020/docs | Beschreibung der Schnittstelle |
| http://localhost:9001/rustfs/console/ | Konsole des Objektspeichers |

Dieselben Adressen gelten für die Umgebung in Containern (`make umgebung`), mit der die
Pipeline prüft. Dort zeigt die Oberfläche den Stand des letzten Baus.

## Dokumentation

| Dokument | Inhalt |
|----------|--------|
| [docs/aufbau.md](docs/aufbau.md) | wer mit wem spricht, der Weg einer Messdatei, was bei welcher Störung gilt |
| [docs/datenmodell.md](docs/datenmodell.md) | Buchführung, Sternschema, Sichten und ihre Regel |
| [docs/entscheide.md](docs/entscheide.md) | was festgelegt wurde und warum, mit den Alternativen |
| [docs/erweitern.md](docs/erweitern.md) | neues Messprogramm, neuer Kennwert, neue Rechenvorschrift, Schemaänderung |
| [docs/betriebshandbuch.md](docs/betriebshandbuch.md) | die häufigsten Störungen: woran man sie sieht, was zu tun ist |
| [docs/aufzeichnung.md](docs/aufzeichnung.md) | was eine Aufzeichnung auf dem Messrechner können muss, falls es noch keine gibt |

Die Abschnitte unten beschreiben jeden Baustein im Einzelnen.

**Einordnung.** Das ist ein Übungsprojekt mit synthetischen Daten. Es zeigt, wie sich ein
solcher Weg bauen lässt, und prüft das mit Tests. Es ist nicht im Betrieb erprobt. Was
für einen Betrieb fehlt, steht am Ende des Betriebshandbuchs.

## Aufbau

| Ordner | Aufgabe | Darf kennen |
|--------|---------|-------------|
| `fachlogik/` | Rechenvorschriften für Kennwerte | nur numpy |
| `plattform/` | Verbuchen, Klassifizieren, Auswerten | Fachlogik, Datenbank |
| `steuerung/` | Stösst die Plattform an, zeichnet Läufe auf (Dagster) | Plattform |
| `schnittstelle/` | Liest für die Oberfläche, setzt die Rollen durch | Plattform, Datenbank, Fachlogik |
| `oberflaeche/` | Oberfläche im Browser (React), eigener Bau | nur die Schnittstelle |
| `agent/` | Übergabedienst auf dem Messrechner | kein anderes Paket |
| `datenbank/` | Schema als Migrationen | kein anderes Paket |
| `simulation/` | Simulierter Prüfstand, schreibt TDMS-Dateien | kein anderes Paket |
| `infra/` | Lokale Umgebung und Speicherprüfung | |

Jeder Ordner ist ein eigenes Python-Paket und lässt sich einzeln bauen. Die Grenzen
zwischen den Paketen prüft die Pipeline.

## Befehle

Alle Befehle. Für die Oberfläche braucht es zusätzlich Node.

```bash
make pruefen            # Format, Linting, Typen, toter Code, Paketgrenzen, Tests
make oberflaeche        # Oberfläche: Linting, Typen, Tests, Bau
make entwicklung        # Objektspeicher, Schnittstelle, Steuerung, Oberfläche als Prozesse, bis Ctrl+C
make entwicklung-aus    # eine laufende Entwicklung aus einem anderen Terminal anhalten
make umgebung           # dasselbe in Containern, mit eigener Datenbank auf Port 5433
make speicherpruefung   # prüft den Objektspeicher gegen die Anforderungen
make datenbanktests     # Migrationen hin und zurück, Bedingungen, Sichten
make umgebungstests     # der ganze Weg: Prüfstand, Übergabe, Verbuchen, Auswerten, Sicht
make sicherung          # Datenbank sichern
make wiederherstellung-probe   # jüngste Sicherung zur Probe einspielen und vergleichen
make typen              # nach einer Änderung der Schnittstelle: Typen der Oberfläche neu erzeugen
make umgebung-aus
uv run daten-erzeugen   # drei Prüfstände schreiben je fünf Lastzyklen nach daten/messrechner
```

Speicherprüfung, Datenbanktests, Umgebungstests und Sicherung laufen gegen die laufende
Entwicklung. Gegen die Container: `make UMGEBUNG=docker datenbanktests` und so weiter. Die
Pipeline in GitHub Actions ruft dieselben Befehle auf, mit den Containern.

**Prüfberichte** setzt LuaLaTeX. Ohne die Pakete läuft alles andere, nur das Erstellen meldet
dann, dass LuaLaTeX fehlt:

```bash
sudo apt-get install --no-install-recommends fonts-texgyre texlive-lang-german \
    texlive-latex-recommended texlive-luatex texlive-pictures
```

## Simulierter Prüfstand

Drei Prüfstände fahren je einen Dauerlauf. Ein Dauerlauf besteht aus Lastzyklen, jeder
Lastzyklus ist eine Messdatei, und in jedem liegen viele Schwingspiele. Über den Dauerlauf
altert der Prüfling: Die Steifigkeit sinkt, das Spiel wächst, die Temperatur steigt.

Geschrieben wird wie an einem Messrechner. Die Datei wächst unter einem vorläufigen Namen
(`.tmp`) und wird am Ende umbenannt. Jeder Prüfstand hat ein anderes erfundenes
Messprogramm, das dieselbe Messung in anderer Form schreibt:

| Prüfstand | Messprogramm | Form |
|-----------|--------------|------|
| P1 | RigControl | deutsche Kanalnamen, eigener Zeitkanal, 1000 Hz |
| P2 | TestSuite | englische Kanalnamen, Zeit als Eigenschaft des Kanals, float32, 500 Hz |
| P3 | DuraLab | Kurznamen, Zähler der Schwingspiele, keine Geschwindigkeit, 2000 Hz |

Kanäle: Kraft als Soll und Ist, Weg, Geschwindigkeit, Temperatur. Im Dateikopf stehen
Prüfstand, Auftrag, Projekt, Versuch, Prüfling, Nummer des Lastzyklus, geplante Zahl der
Lastzyklen und Startzeit.

**In der Oberfläche.** In der Entwicklung laufen die Prüfstände P1 bis P4 als eigener Dienst
mit ihren Übergabediensten (`pruefstaende`, Port 9030). Die Seite «Prüfstände» stösst einen
oder mehrere Lastzyklen an, wahlweise mit Störfall, langsam geschrieben, oder beginnt einen
neuen Dauerlauf. Ein Dauerlauf kann bis zu seiner geplanten Länge durchlaufen, mit Pausen
zwischen den Lastzyklen, und lässt sich nach dem laufenden Lastzyklus anhalten. Ein Störfall
kann mitten im Lauf beginnen («ab Lastzyklus»), so zeigt die Profillaufüberwachung, wie ein
guter Lauf kippt. Die Datei geht den echten Weg: Übergabedienst, Speicher, Eingang,
Steuerung. Auf «Stand» ist zu sehen, wie sie durch die Stationen läuft. Im Betrieb gibt es
weder den Dienst noch die Seite.

Störfälle auf Abruf, mit denen Übergabedienst und Plattform umgehen müssen:

```bash
uv run daten-erzeugen --stoerfall abbruch         # .tmp-Datei bleibt liegen
uv run daten-erzeugen --stoerfall nachlieferung   # gleicher Name, anderer Inhalt
uv run daten-erzeugen --stoerfall doppelt         # gleicher Name, gleicher Inhalt
uv run daten-erzeugen --stoerfall unbekannt       # Messprogramm ohne Regel
uv run daten-erzeugen --stoerfall kanal-fehlt     # Lastzyklus ohne Temperatur
# nur in der Oberfläche: regelabweichung, der Regler folgt schlecht und reisst die Grenzen
uv run daten-erzeugen --von 6 --bis 8 --tempo 1   # Dauerlauf fortsetzen, langsam schreiben
```

Gleiche Eingabe ergibt dieselben Dateien, Byte für Byte.

## Übergabedienst

Der Dienst läuft auf dem Messrechner (`agent/`). Er hängt von keinem anderen Paket ab und
spricht nur mit dem Objektspeicher. Ein Durchlauf:

1. **Hochladen.** Nur Dateien mit endgültigem Namen, mit SHA-256. Der Speicher lehnt ab,
   wenn der Inhalt nicht zur Prüfsumme passt. Der Schlüssel folgt Prüfstand und Datum:
   `rohdaten/P1/2026/03/04/P1-V001_0002.tdms`. Jede Datei trägt mit, seit wann sie fertig
   war (`fertig-seit`). Was nicht hochgeht, nennt das Lebenszeichen mit Grund.
2. **Quittungen abholen.** Die Plattform legt nach dem Verbuchen eine Quittung in den
   Speicher. Der Messrechner braucht so keinen Zugang zur Datenbank.
3. **Lokal löschen.** Nur was quittiert ist und noch denselben Inhalt hat, nach einer
   Frist von 14 Tagen. Bei Platzmangel weichen die ältesten quittierten Dateien früher.
4. **Liegen gebliebene `.tmp`-Dateien melden,** nach 24 Stunden ohne Änderung.
5. **Entscheide des Labors** zu solchen Dateien ausführen.
6. **Berichten,** was abgeholt, gelöscht oder wieder da ist, unter `berichte/`. Die
   Plattform verbucht es an den Fassungen. Bis der Bericht im Speicher liegt, bleibt er im
   Journal.
7. **Lebenszeichen** hinterlassen, mit freiem Platz, den Dateien, die noch lokal liegen, und
   dem Lastzyklus, der gerade geschrieben wird. Für ihn liest der Dienst mit: Nach der
   Vorgabe der Plattform (`vorgaben/<Prüfstand>.json`) rechnet er die Regelgüte über alles
   bisher Geschriebene, Stück für Stück, ohne die Datei jedes Mal ganz zu lesen.

Ein Journal (SQLite) auf dem Messrechner merkt sich, was übergeben wurde. Daran erkennt
der Dienst eine doppelte Lieferung (gleiche Prüfsumme, wird übergangen) und eine
Nachlieferung (anderer Inhalt, geht unter demselben Schlüssel als neue Fassung hoch).

```bash
uv run --env-file infra/lokal.env uebergabe agent/uebergabe.beispiel.toml --einmal   # ein Durchlauf
uv run --env-file infra/lokal.env uebergabe agent/uebergabe.beispiel.toml            # läuft dauernd
```

Für ein Messprogramm, das nicht unter `.tmp` schreibt, gibt es einen Ausweichweg: Eine
Datei gilt erst als fertig, wenn sie sich eine Wartefrist lang nicht geändert hat.

6. **Entscheide ausführen.** Zu einer gemeldeten `.tmp`-Datei entscheidet das Labor in der
   Oberfläche: als abgebrochen übergeben oder verwerfen. Der Dienst holt den Entscheid aus
   dem Speicher und führt ihn aus.

Nicht im Beispiel: die Einrichtung als Windows-Dienst und Dateien über 4 GB.

## Plattform

Die Plattform (`plattform/`) macht aus einem Objekt im Speicher einen Eintrag in der
Buchführung und Kennwerte in der Datenbank.

**Verbuchen.** Der Speicher meldet jede neue Messdatei an den Eingang, einen kleinen
Webdienst. Die Meldung ist nur der Anstoss: Verbucht wird, was der Speicher zu dem
Schlüssel tatsächlich hat. Eine doppelte, vertauschte oder erfundene Meldung richtet
deshalb nichts an. Jede Fassung im Speicher wird zu einer Fassung in der Buchführung, in
der Reihenfolge des Speichers. Danach geht die Quittung in den Speicher.

**Abgleich.** Er vergleicht alle Schlüssel im Speicher mit der Buchführung. Was dort fehlt,
wird nachverbucht, eine fehlende Quittung nachgeschrieben. Fehlt eine verbuchte Datei im
Speicher, bekommt sie einen Löschvermerk mit Zeit und einem Ereignis. Taucht sie wieder
auf, wird der Vermerk zurückgenommen.

**Verarbeiten.** Die gültige Fassung wird geholt und untersucht, ohne Datenbank:

1. Messprogramm an der Struktur der Datei erkennen, mit den Regeln, wie sie gerade gelten:
   aus der Datenbank, mit Fassungen und Ausnahmen je Prüfstand (`regeln.py`, `regelwerk.py`).
   Untersuchung und Fassung halten fest, mit welcher Regel gelesen wurde und wie die Datei
   aufgebaut ist.
2. Stammdaten aus dem Dateikopf lesen
3. Kanäle einheitlich benennen und in die Einheiten des Verzeichnisses umrechnen
4. Kennwerte mit der Fachlogik rechnen, Vorschau bilden

Das Ergebnis wird in einer Transaktion geschrieben: Versuch, Dimensionen, Kennwerte mit
Fassung und Version, Status «geprüft». Oder die Datei geht mit Grund in die Quarantäne:

| Grund | Beispiel |
|-------|----------|
| Keine Regel passt | fremdes Messprogramm |
| Prüfstand im Schlüssel und im Dateikopf verschieden | Datei im falschen Ordner abgelegt |
| Versuch fehlt im Dateikopf | |
| Einheit nicht bekannt | Kraft in `lbf` |
| Datei nicht lesbar oder Kanäle verschieden lang | beschädigte Datei |

Ein technischer Fehler (Speicher oder Datenbank nicht erreichbar) ist kein Grund für die
Quarantäne. Die Datei bleibt «eingegangen» und wird beim nächsten Lauf wieder versucht.
Trifft während der Auswertung eine Nachlieferung ein, wird das Ergebnis verworfen.

**Vorschau.** Je Kanal eine Hüllkurve aus Minimum und Maximum über höchstens 2000
Abschnitte, als JSON im Speicher unter `vorschau/…`. Spitzen gehen dabei nicht verloren.

**Freigabe.** Die Plattform rechnet mit der installierten Version der Fachlogik. Das Labor
sieht deren Kennwerte erst nach der Freigabe. Die Neuberechnung rechnet danach die älteren
Dateien nach, deren Werte der alten Version bleiben in der Tabelle. Eine Datei, die
zwischen dem Ausrollen einer neuen Version und ihrer Freigabe eingeht, erscheint erst mit
der Freigabe.

**Prüfbericht.** Je Dauerlauf ein PDF im Querformat: Deckblatt, Ergebnis mit Inhalt, dann je
Seite ein Diagramm zu Regelgüte, Verlauf und Kollektiv, am Schluss die Herkunft der Daten
(`plattform/…/pruefbericht/`). Jede Seite hat einen Namen, als Lesezeichen und als
Seitenbezeichnung. Im PDF stecken die Kennwerte als CSV zum Nachrechnen, das Format ist
PDF/A-3 für die Ablage auf Jahre. Der Bericht zeigt nur Kennwerte freigegebener Rechenvorschriften. Sind alle geplanten Lastzyklen ausgewertet, erstellt die
Steuerung den Entwurf. Für einen abgebrochenen Lauf oder einen Zwischenstand gibt es einen
Knopf auf der Seite des Versuchs. Freigeben muss ihn die Fachverantwortung, ihr Name steht
danach im PDF. Ändern sich die Daten oder die Rechenvorschrift, entsteht eine neue Fassung,
die alte bleibt. Was sich seit der letzten freigegebenen geändert hat, steht auf Seite 3. Daten,
CSV, TeX und PDF liegen im Speicher unter `pruefberichte/`.

**Vergleich mehrerer Läufe.** Auf der Seite «Versuche» zwei bis sechs Dauerläufe ankreuzen und
als PDF herunterladen: Kopfdaten und Kennwerte nebeneinander, dann je Seite ein Diagramm mit
allen Läufen übereinander, im Anhang dieselben CSV mit einer Spalte für den Lauf. Der zuerst
gewählte Lauf ist der Bezug für die Abweichungen. Verläufe werden beim letzten Lastzyklus
verglichen, den alle haben. Seite 2 sagt, was gegen den Vergleich spricht, etwa verschiedene
Rechenvorschriften. Das ist ein Arbeitsmittel: Es entsteht bei jedem Abruf neu, wird nicht
abgelegt und trägt auf jeder Seite «Auswertung, nicht freigegeben».

**Vergleichsbericht.** Geht ein Vergleich an einen Kunden, legt man ihn als Bericht ab. Er
bekommt eine Kennung (VB-0001), und für ihn gilt dasselbe wie für den Prüfbericht: nummerierte
Fassungen, Entwurf und Freigabe mit Namen, eine freigegebene Fassung ändert sich nie. Ablegen
und freigeben geht nur, wenn zu jedem Lauf der heutige Prüfbericht freigegeben ist. Eine neue
Fassung entsteht nur von Hand und nennt, was seit der letzten freigegebenen anders ist.

**Weitergabe.** Zu jeder freigegebenen Fassung lässt sich eintragen, welcher Kunde sie wann
bekommen hat. Verschickt wird hier nichts. Ist später eine neue Fassung freigegeben, steht auf
«Stand», welcher Kunde noch die alte hat. Braucht er die neue nicht, ist auch das ein Eintrag,
mit Begründung. Einträge lassen sich nicht löschen.

```bash
alias plattform="uv run --env-file infra/lokal.env plattform"
plattform stand                          # Dateien je Status, Versionen der Rechenvorschrift
plattform abgleich                       # Speicher und Buchführung ausgleichen
plattform verarbeiten                    # eingegangene Dateien klassifizieren und auswerten
plattform verarbeiten --auch-quarantaene # nach einer neuen Regel noch einmal versuchen
plattform freigeben 1.0.0 --wer "Name"   # Version der Rechenvorschrift freigeben
plattform neuberechnen                   # geprüfte Dateien mit der neuen Version nachrechnen
```

Der Eingang hängt an der Schnittstelle und läuft mit ihr. Verarbeiten,
Abgleich und Neuberechnung stösst die Steuerung an. Die Befehle bleiben für den Fall, dass
sie steht.

Nicht enthalten: Zeitangaben ohne Zeitzone gelten als UTC, und der Tag einer Messung ist
der Tag in UTC. In einem Labor wäre die Zeitzone eine Einstellung.

### Den Weg von Hand nachvollziehen

```bash
make entwicklung           # in einem eigenen Terminal, der Rest in einem zweiten
uv run daten-erzeugen --bis 2 --stoerfall unbekannt --stoerfall abbruch
for p in P1 P2 P3 P4; do   # je Messrechner ein Übergabedienst
  sed "s/P1/$p/g" agent/uebergabe.beispiel.toml > /tmp/uebergabe-$p.toml
  uv run --env-file infra/lokal.env uebergabe /tmp/uebergabe-$p.toml --einmal
done
plattform stand            # nach einer halben Minute: 6 geprüft, 1 in Quarantäne
plattform freigeben 1.0.0 --wer "Name"
```

Zwischen dem Hochladen und dem Status «geprüft» ruft niemand etwas auf: Der Speicher
meldet, der Eingang verbucht, die Steuerung findet die Datei und lässt sie verarbeiten.

Was dabei entstanden ist:

| Wo | Was zu sehen ist |
|----|------------------|
| http://localhost:9001 (Zugang in `infra/lokal.env`) | Messdateien mit Fassungen, Quittungen, Vorschauen, Lebenszeichen, Berichte |
| `buch.datei`, `buch.fassung` | jede Datei mit Status, Grund der Quarantäne, Prüfsumme je Fassung |
| `buch.ereignis` | jede Statusänderung mit Zeit, Grund und Auslöser |
| `buch.abgleich` | jeder Lauf des Abgleichs mit dem, was er gefunden hat |
| http://localhost:8080 | die Oberfläche: alles Obige ohne Befehlszeile, siehe unten |
| http://localhost:3000 | jeder Lauf der Steuerung mit Protokoll, Wiederholungen und Dauer |
| `kennwerte.sicht_kennwerte`, `sicht_regelguete`, `sicht_kollektiv` | was das Labor sieht |

```bash
docker exec -it pruefdaten-datenbank-1 psql -U pruefdaten -c \
  "SELECT pruefstand, lastzyklus, signal, kennwert, wert, einheit FROM kennwerte.sicht_kennwerte"
```

## Steuerung

Die Steuerung (`steuerung/`, Dagster) stösst die Arbeit der Plattform an und zeichnet jeden
Lauf auf. Sie entscheidet nichts über eine Datei: Der Status steht in der Buchführung, und
was zu tun ist, liest die Steuerung dort. Fällt sie aus, geht nichts verloren. Die Dateien
warten als «eingegangen».

| Was | Wann | Tut |
|-----|------|-----|
| Sensor `eingegangene_dateien` | alle 10 Sekunden | startet je eingegangener Datei einen Lauf `verarbeiten` |
| Zeitplan `abgleich_alle_15_minuten` | alle 15 Minuten | Lauf `abgleichen`, das Ergebnis steht in `buch.abgleich` |
| Sensor `nachzurechnende_dateien` | alle 30 Sekunden | rechnet nach der Freigabe der installierten Version die älteren Dateien nach, je Datei ein Lauf |
| Sensor `faellige_pruefberichte` | jede Minute | erstellt zu fertigen Dauerläufen den Prüfbericht als Entwurf, neu auch, wenn sich seine Daten geändert haben |
| Auftrag `neuberechnung` | von Hand | dasselbe in einem Lauf, falls der Sensor nicht genügt |

- **Ein Lauf je Datei, Fassung und Anstoss.** Derselbe Anstoss ergibt nie zwei Läufe. Eine
  Nachlieferung oder ein «erneut versuchen» ist ein neuer Anstoss.
- **Technische Fehler werden wiederholt,** dreimal nach 30, 60 und 120 Sekunden. Bleibt es
  beim Fehler, steht er mit Zeit und Zahl der Versuche an der Datei (`buch.datei.fehler`).
  Der Sensor versucht es dann nicht endlos weiter, sondern wartet auf einen neuen Anstoss.
- **Quarantäne ist ein Ergebnis, kein Fehler.** Sie wird nicht wiederholt.
- **Höchstens vier Läufe gleichzeitig,** der Rest wartet in der Reihe.

Dagster hält Läufe und Protokolle in einer eigenen Datenbank, getrennt von der
Buchführung. Lokal laufen Oberfläche und Hintergrunddienst zusammen (`dagster dev`), im
Betrieb wären es zwei getrennte Dienste.

## Schnittstelle

Die Oberfläche greift nie auf Datenbank oder Speicher zu. Alles geht durch die
Schnittstelle (`schnittstelle/`, FastAPI), und sie setzt die Rollen durch. Ihre
Beschreibung steht unter http://localhost:9020/docs.

| Rolle | Darf |
|-------|------|
| lesen | alles ansehen, Originaldateien herunterladen. Braucht jede Person, auch zu einer anderen Rolle dazu |
| pruefen | Dateien in der Quarantäne oder mit Fehler neu anstossen, über abgebrochene Läufe entscheiden, Prüfberichte erstellen, Vergleiche als Bericht ablegen, Weitergaben eintragen |
| fachverantwortung | Rechenvorschriften, Prüfberichte und Vergleichsberichte freigeben, Weitergaben eintragen |
| verwaltung | den Abgleich sofort auslösen |

| Weg | Liefert |
|-----|---------|
| `GET /api/anmeldung` | wie man sich anmeldet, der einzige Weg ohne Anmeldung |
| `GET /api/ich`, `/ich/handlungen` | wer angemeldet ist, mit Gruppen und Rollen, und was unter der eigenen Kennung steht |
| `GET /api/stand` | Dateien je Status, Rückstau, fehlgeschlagene Läufe, letzter Kontakt je Messrechner, liegen gebliebene `.tmp`, letzter Abgleich, belegter Speicher |
| `GET /api/dateien` | Liste mit Filtern nach Status, Prüfstand, Versuch und Namen |
| `GET /api/dateien/{id}` | Fassungen mit Prüfsumme und Quittung, Verlauf der Ereignisse, Stammdaten |
| `GET /api/dateien/{id}/kennwerte` | Kennwerte mit Herkunft. Ohne Angaben die Werte, die das Labor sieht. Mit `fassung` und `version` jede andere Rechnung, etwa eine noch nicht freigegebene |
| `GET /api/dateien/{id}/kollektiv` | Matrix von und nach |
| `GET /api/dateien/{id}/vorschau`, `/original` | Hüllkurven, Messdatei zum Herunterladen |
| `POST /api/dateien/{id}/anstoss` | noch einmal verarbeiten |
| `GET /api/versuche/{id}/verlauf`, `/kollektiv` | Kennwerte je Lastzyklus, Kollektive zusammengezählt |
| `GET /api/versuche/{id}/pruefberichte`, `POST` ebenda | Fassungen des Prüfberichts, neue Fassung erstellen |
| `GET /api/pruefberichte/{id}/pdf`, `POST …/freigabe` | PDF herunterladen, freigeben |
| `GET /api/vergleich/pdf?versuch_id=1&versuch_id=2` | zwei bis sechs Läufe im Vergleich als PDF, der erste ist der Bezug |
| `GET /api/vergleiche`, `POST` ebenda | abgelegte Vergleiche, einen neuen ablegen |
| `GET /api/vergleiche/{id}/pruefberichte`, `POST` ebenda | Fassungen des Vergleichsberichts, neue Fassung erstellen. PDF und Freigabe wie beim Prüfbericht |
| `POST /api/pruefberichte/{id}/weitergaben`, `GET /api/kunden` | eintragen, wer eine Fassung bekommen hat, bisherige Kunden |
| `GET /api/rechenvorschriften`, `POST …/freigabe` | Versionen, Freigabe |
| `GET /api/regeln` | Regeln der Klassifizierung, Signale, Umrechnungen, Klassen |
| `POST /api/liegen-geblieben/entscheid` | über eine liegen gebliebene Messung entscheiden |
| `GET /api/ueberwachung` | die Grössen des Stands als einzelne Zahlen, für die Überwachung der IT |

**Anmeldung.** Es gibt zwei Verfahren, die Prüfung der Rollen ist bei beiden dieselbe:

- **OpenID Connect**, in den Containern (`make umgebung`) und so auch im Betrieb. Die Oberfläche
  leitet zum Anmeldedienst weiter (Authorization Code Flow mit PKCE) und erneuert den Zugang im
  Hintergrund. Die Schnittstelle prüft bei jeder Anfrage das Token: Signatur, Aussteller,
  Empfänger, Ablauf. Gruppen des Anmeldedienstes werden zu Rollen, die Zuordnung steht in der
  Einstellung. Ohne passende Gruppe sieht man nur, wer man ist.
- **Erfundene Personen**, in der lokalen Entwicklung (`make entwicklung`): Man ist gleich
  angemeldet und wechselt oben in der Leiste. Das geht nur, wenn `make entwicklung` die
  Schnittstelle startet und die Datenbank auf demselben Rechner liegt, sonst startet sie nicht.
  Ihre Zugänge nennt die Schnittstelle nur Anfragen von diesem Rechner.

In den Containern ist Keycloak der Anmeldedienst, mit fünf erfundenen Konten: `lea`, `paul`,
`frieda`, `vera` und `otto`, der zu keiner Gruppe gehört. Kennwort überall `nur-lokal`. Für einen
anderen Dienst ändert sich nur die Einstellung (`SCHNITTSTELLE_OIDC_…`, beschrieben in
`schnittstelle/…/oidc.py`). Erprobt ist das nur mit Keycloak, nicht mit Entra ID oder AD FS.

Neben jedem Namen speichert die Plattform die unveränderliche Kennung der Person, bei Freigaben
auch die Rolle. Die Seite «Mein Zugang» zeigt Kennung, Gruppen, Rollen und was unter der eigenen
Kennung festgehalten ist.

Von der Konsole, in der lokalen Entwicklung:

```bash
curl -H "Authorization: Bearer lesen-nur-lokal-0000" localhost:9020/api/stand
```

## Oberfläche

Unter http://localhost:8080. In der lokalen Entwicklung ist man gleich angemeldet und wechselt
die Person oben in der Leiste über das Kolben-Symbol. In den Containern (`make umgebung`) meldet
man sich bei Keycloak an, etwa als `paul` mit `nur-lokal`.
Jede Funktion der Plattform lässt sich hier ansehen und nachprüfen:

| Seite | Zeigt | Prüft |
|-------|-------|-------|
| Stand | Dateien je Status, Rückstau, fehlgeschlagene Läufe, letzter Kontakt je Messrechner, liegen gebliebene `.tmp`, letzter Abgleich | Übergabedienst, Verbuchen, Abgleich |
| Dateien | jede Messdatei mit Status, gefiltert nach Status, Prüfstand, Versuch und Namen | Verbuchen |
| Datei, Reiter Kennwerte | Kennwerte je Kanal, Regelgüte, Kennwerte der Messdatei. Darüber die Herkunft: Fassung, Prüfsumme, Rechenvorschrift, Zeitpunkt, und ob das Labor diese Werte sieht | Auswerten |
| Datei, Vergleich | zwei Rechnungen nebeneinander mit Differenz: alte und neue Fassung, freigegebene und noch nicht freigegebene Version | Nachlieferung, Freigabe |
| Datei, Reiter Zeitreihe | Hüllkurve je Kanal, ein anderer Lastzyklus lässt sich darüberlegen | Vorschau |
| Datei, Reiter Kollektiv | Matrix von und nach, umschaltbar auf gefaltet | Rainflow |
| Datei, Reiter Fassungen und Verlauf | jede Fassung mit Prüfsumme, Quittung und Originaldatei, jedes Ereignis mit Zeit, Grund und Auslöser | Nachlieferung, Löschvermerk, Quittung |
| Quarantäne | Dateien mit Grund, getrennt nach Quarantäne und technischem Fehler, mit «Erneut verarbeiten» | Klassifizieren, Wiederholung |
| Versuche | Verlauf jedes Kennwerts über die Lastzyklen, Kollektiv des Dauerlaufs. Ein Punkt führt zur Messdatei | Vergleichbarkeit über den Dauerlauf |
| Versuche, Läufe ankreuzen | Vergleich als PDF: Kopfdaten, Kennwerte mit Abweichung vom Bezug, alle Läufe je Diagramm. Oder «Als Bericht ablegen» | Vergleichbarkeit zwischen Dauerläufen |
| Vergleiche | abgelegte Vergleiche mit Fassungen, Freigabe, und ob jeder Lauf einen freigegebenen Prüfbericht hat | Vergleichsbericht |
| Versuch und Vergleich, Weitergabe an Kunden | wer welche Fassung bekommen hat und wem die neue fehlt | Weitergabe |
| Mein Zugang (oben auf den Namen) | Kennung, Gruppen mit ihrer Rolle, eigene Handlungen mit Name und Rolle von damals | Anmeldung, Zuordnung der Rollen, Kennung neben jedem Namen |
| Rechenvorschriften | Versionen, Freigabe, noch nicht nachgerechnete Dateien | Freigabe, Neuberechnung |
| Regeln | Zuordnung der Kanäle je Messprogramm mit Fassung und Ausnahmen je Prüfstand, was keine Regel kennt, Vorschläge mit Vorschau und Freigabe, Einheiten, Klassen | Klassifizieren, Regeln pflegen |

Gebaut mit React, Vite und [`@eifi1/ui-kit`](https://github.com/Eifi1/ui-kit). Die Typen der
Antworten entstehen aus der Beschreibung der Schnittstelle (`make typen`). Die Pipeline
prüft, dass sie dazu passen.

```bash
cd oberflaeche && npm install && npm run dev   # Entwicklung gegen die lokale Umgebung
```

## Betrieb

- **Meldungen.** Die Seite «Stand» nennt, wo jemand hinsehen muss, und die Rolle, an die
  es geht: Fachliches an Prüfen, Technisches an die Verwaltung.
- **Abgebrochene Läufe.** Eine `.tmp`-Datei, die sich 24 Stunden nicht ändert, wird
  gemeldet. Das Labor entscheidet: als abgebrochen übergeben (Status «abgebrochen»,
  Vorschau, keine Kennwerte) oder verwerfen.
- **Sicherung.** `make sicherung` schreibt die Datenbank, `make wiederherstellung-probe`
  spielt sie in eine leere Datenbank ein und vergleicht die Zahl der Zeilen je Tabelle.
- **Wiederaufbau.** Geht die Datenbank verloren, bauen Abgleich und Auswertung die
  Kennwerte aus dem Speicher neu auf. Ein Test prüft das.
- **Handbuch.** [docs/betriebshandbuch.md](docs/betriebshandbuch.md) für die häufigsten
  Störungen.

## Fachlogik

Das Paket `fachlogik` rechnet nur. Es bekommt Zahlenreihen und gibt Kennwerte zurück, es
liest keine Dateien und kennt keine Datenbank. Seine Versionsnummer ist die Version der
Rechenvorschrift und wird mit jedem Kennwert gespeichert.

| Rechenvorschrift | Ergebnis |
|------------------|----------|
| Grundkennwerte je Kanal | Minimum, Maximum, Mittelwert, Anzahl Werte |
| Regelgüte je Regelkreis | mittlere Abweichung (MAE), RMSE, grösste Abweichung, R² |
| Leistung | berechneter Kanal aus Kraft und Geschwindigkeit, mit Grundkennwerten |
| Arbeit | Summe der Leistung über die Messdatei |
| Hauptfrequenz | stärkste Frequenz der Kraft |
| Kollektiv | Anzahl Schwingspiele je Klasse von und Klasse nach, für Soll und Ist |
| Je Messdatei | Dauer, Abtastrate, Anzahl Schwingspiele, Steifigkeit |

Einige Festlegungen:

- **Schwingspiele** werden mit Rainflow nach dem Vier-Punkt-Verfahren gezählt. Eine
  Hysterese von einer Klassenbreite hält Rauschen fern. Das Residuum wird verdoppelt und
  noch einmal gezählt: Der Lastzyklus gilt als Block, der sich wiederholt. So lassen sich
  die Kollektive der Lastzyklen eines Dauerlaufs addieren. Ein Test vergleicht das Ergebnis
  mit dem Paket `rainflow`, das nach ASTM E1049-85 zählt.
- **Das Kollektiv ist eine Matrix.** Ein Schwingspiel läuft von einem Wert zu einem anderen
  und zurück. Klassiert werden beide Werte. Schwingbreite, Mittelwert und Richtung folgen
  daraus und stehen in der Sicht `sicht_kollektiv`.
- **Die Richtung ist nur bei verschachtelten Schleifen bestimmt.** Bei einer Folge gleich
  grosser Schwingspiele entscheidet das Rauschen, ob eines als steigend oder fallend
  gezählt wird. Wer die Richtung nicht braucht, zählt beide Hälften der Matrix zusammen.
- **Klassen** liegen mittig auf Vielfachen der Klassenbreite. Die Grenzen sind fest, neue
  Grenzen sind eine neue Fassung.
- **MAE und RMSE** statt der rohen Summen, weil diese mit der Länge der Messdatei wachsen.
  R² bleibt bei konstantem Sollwert leer.
- **Fehlt ein Kanal, fehlt der Kennwert.** Ohne Geschwindigkeit gibt es keine Leistung und
  keine Arbeit. Es wird nichts ersatzweise abgeleitet.
- **Das Verzeichnis** (`verzeichnis.py`) nennt Kanäle, Kennwertarten, Regelkreise und
  Klassen mit ihren Einheiten. Je Messgrösse gilt eine Einheit.

**Prüfdateien.** In `fachlogik/tests/pruefdateien` liegen gespeicherte Signale und
`erwartet.json` mit den Kennwerten, die für eine Version bestätigt wurden. Weicht ein
Ergebnis ab oder ändert sich die Version, schlägt die Prüfung fehl, bis neu bestätigt ist.
In einem Labor wären es Ausschnitte echter Messungen, bestätigt von der Fachverantwortung.
Hier sind es Signale, deren Kennwerte sich von Hand nachrechnen lassen: eine Feder mit
Dämpfer, sinusförmig bewegt.

```bash
uv run pruefdateien fachlogik/tests/pruefdateien                      # vergleichen
uv run pruefdateien fachlogik/tests/pruefdateien --bestaetigen "Wer"  # neu festschreiben
```

## Datenbank

Das Schema entsteht nur aus Migrationen (Alembic). Angewendete Migrationen werden nie
geändert, Umbauten laufen in zwei Schritten: erst erweitern, später abbauen.

**Bereich `buch`: Buchführung der Messdateien, normalisiert.** Hier wird laufend
geschrieben und geändert, jede Tatsache steht an genau einer Stelle.

| Tabelle | Eine Zeile ist |
|---------|----------------|
| `pruefstand` | ein Prüfstand |
| `versuch` | ein Dauerlauf mit Auftrag, Projekt und Prüfling |
| `datei` | eine Messdatei mit Status, Löschvermerk und letztem technischem Fehler |
| `fassung` | eine Lieferung dieser Datei mit Prüfsumme und Grösse |
| `ereignis` | eine Statusänderung mit Zeit, Grund und Auslöser |
| `abgleich` | ein Lauf des Abgleichs mit dem, was er gefunden hat |

**Bereich `kennwerte`: Sternschema für die Auswertung.** Die Fakten zeigen direkt auf
flache Dimensionen. Die Tabellen sind nach Körnung getrennt, nicht nach Kennwertart.

| Faktentabelle | Eine Zeile ist | Inhalt |
|---------------|----------------|--------|
| `fakt_kennwert_kanal` (breit) | Messdatei und Kanal | Minimum, Maximum, Mittelwert |
| `fakt_kennwert_zusatz` (schmal) | Messdatei, Kanal und Kennwertart | neue und besondere Kennwerte |
| `fakt_kennwert_datei` | Messdatei | Dauer, Abtastrate, Anzahl Schwingspiele, Steifigkeit, Arbeit |
| `fakt_regelguete` (breit) | Messdatei und Regelkreis | Abweichung zwischen Soll und Ist |
| `fakt_kollektiv` | Messdatei, Kanal, Klasse von und Klasse nach | Anzahl Schwingspiele |

Dimensionen: Prüfstand, Versuch, Messdatei, Kanal, Kennwertart, Regelkreis, Klasse, Datum.
Sie werden ohne Historisierung geführt. Die Fakten zeigen auf künstliche Schlüssel, damit
eine Historisierung später ohne Umbau der Fakten dazukommen kann.

Jede Faktenzeile trägt die Fassung der Messdatei und die Version der Rechenvorschrift. Neu
gerechnete Werte kommen dazu, alte bleiben. Die Sichten `sicht_kennwerte`,
`sicht_messdatei`, `sicht_regelguete` und `sicht_kollektiv` zeigen je Messdatei nur die
gültige Fassung und davon die zuletzt freigegebene Version. Nach einer Nachlieferung
zeigen sie nichts, bis die neue Fassung ausgewertet ist.

Mehr dazu, mit Schaubildern: [docs/datenmodell.md](docs/datenmodell.md).

## Speicherprüfung

`infra/speicherpruefung` prüft einen Speicher mit S3-Schnittstelle auf das, was der Weg
einer Messdatei braucht. Die Prüfung kennt kein bestimmtes Produkt.

| Anforderung | Wozu |
|-------------|------|
| Eine Nachlieferung ergibt eine neue Fassung, die alte bleibt | Rohdaten werden nie überschrieben |
| Löschen setzt nur einen Vermerk | Eine versehentliche Löschung ist umkehrbar |
| Die Prüfsumme wird gespeichert | Der Inhalt ist später nachprüfbar |
| Eine falsche Prüfsumme wird abgelehnt | Unterwegs veränderte Dateien kommen nicht an |
| Unvollständiges Hochladen ist nicht sichtbar | Eine Datei ist ganz da oder gar nicht |
| Der Löschschutz hält eine Fassung | Rohdaten sind für eine Frist nicht löschbar |
| Ein neues Objekt wird gemeldet | Das Verbuchen startet ohne Abfragen |

Gegen einen anderen Speicher:

```bash
SPEICHER_ENDPUNKT=https://… SPEICHER_ZUGANG=… SPEICHER_GEHEIMNIS=… make speicherpruefung
```

## Werkzeuge

| Bereich | Werkzeuge |
|---------|-----------|
| Python 3.14 | uv, numpy, npTDMS, SQLAlchemy 2, Alembic, psycopg 3, boto3, FastAPI, Dagster |
| Prüfen | ruff, mypy (strict), vulture, import-linter, pytest, pip-audit |
| Oberfläche | React 19, TypeScript, Vite, Tailwind, `@eifi1/ui-kit`, vitest, oxlint |
| Lokale Entwicklung | Prozesse mit Neuladen (uvicorn, Vite), PostgreSQL 17, RustFS |
| Umgebung in Containern | Docker Compose, PostgreSQL 17, RustFS, nginx |
| Pipeline | GitHub Actions, ruft dieselben `make`-Befehle auf wie lokal |

| Tests | Anzahl | Brauchen |
|-------|--------|----------|
| `make pruefen` | 157 | nichts |
| `make oberflaeche` | 34 | Node |
| `make speicherpruefung` | 7 | die laufende Entwicklung oder Umgebung |
| `make datenbanktests` | 15 | die laufende Entwicklung oder Umgebung |
| `make umgebungstests` | 55 | die laufende Entwicklung oder Umgebung |
