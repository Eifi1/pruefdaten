# Bausteine

Jeder Baustein im Einzelnen, in der Reihenfolge, in der eine Messdatei an ihnen vorbeikommt.
Wie sie zusammenspielen, steht in [aufbau.md](aufbau.md).

## Simulierter Prüfstand

Vier Prüfstände fahren je einen Dauerlauf. Ein Dauerlauf besteht aus Lastzyklen, jeder
Lastzyklus ist eine Messdatei, und in jedem liegen viele Schwingspiele. Über den Dauerlauf
altert der Prüfling: Die Steifigkeit sinkt, das Spiel wächst, die Temperatur steigt.

Geschrieben wird wie an einem Messrechner. Die Datei wächst unter einem vorläufigen Namen
(`.tmp`) und wird am Ende umbenannt. Jeder Prüfstand hat ein anderes erfundenes
Messprogramm. P1 bis P3 schreiben dieselbe Messung in anderer Form, P5 eine mit mehreren
Regelkreisen:

| Prüfstand | Messprogramm | Form |
|-----------|--------------|------|
| P1 | RigControl | deutsche Kanalnamen, eigener Zeitkanal, 1000 Hz |
| P2 | TestSuite | englische Kanalnamen, Zeit als Eigenschaft des Kanals, float32, 500 Hz |
| P3 | DuraLab | Kurznamen, Zähler der Schwingspiele, keine Geschwindigkeit, 2000 Hz |
| P5 | AxisLab | Namen mit Set und Act, Kraft in kN und Druck in MPa, 500 Hz |

Kanäle von P1 bis P3: Kraft als Soll und Ist, Weg, Geschwindigkeit, Temperatur. P5 regelt
Weg, Drehmoment, Druck, Temperatur und Feuchte, jeweils mit Soll und Ist, und misst die Kraft
nur mit. Sein Klimaprofil läuft je Lastzyklus einmal durch, stark gerafft. Im Dateikopf stehen
Prüfstand, Auftrag, Projekt, Versuch, Prüfling, Nummer des Lastzyklus, geplante Zahl der
Lastzyklen und Startzeit.

**In der Oberfläche.** In der Entwicklung laufen die Prüfstände P1 bis P5 als eigener Dienst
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
5. **Entscheide ausführen.** Zu einer gemeldeten `.tmp`-Datei entscheidet das Labor in der
   Oberfläche: als abgebrochen übergeben oder verwerfen. Der Dienst holt den Entscheid aus
   dem Speicher und führt ihn aus, aber nur, wenn die Datei noch die ist, über die
   entschieden wurde.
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

Lässt sich eine Datei nicht lesen oder löschen, etwa weil ein anderes Programm sie gesperrt hält,
geht es mit den anderen weiter. Scheitert ein ganzer Schritt, laufen die übrigen trotzdem, und
der nächste Durchlauf versucht es wieder. Was nicht ging, steht im Protokoll auf der Konsole.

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
sieht deren Kennwerte erst nach der Freigabe. Die Neuberechnung rechnet danach die
betroffenen älteren Dateien nach (`nachrechnen.py`): jene mit den Signalen einer Rechnung,
die sich gegenüber den sichtbaren Werten geändert hat. Für die anderen gelten die bisherigen
Werte weiter. Werte der alten Version bleiben in der Tabelle. Eine Datei, die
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

### FE-Rechnungen

`plattform/…/fe/` rechnet einen erfundenen Zugstab mit CalculiX, nichtlinear, in einem oder zwei
Schritten. Wer eine Rechnung startet, stellt sie in die Reihe (`buch.fe_rechnung`). Die Steuerung
holt sie dort ab und startet den Solver als eigenen Prozess.

**Wo gerechnet wird.** Ohne weitere Angaben auf dem Rechner der Steuerung. Mit `FE_SLURM_ORDNER`
geht jede Rechnung als Auftrag an einen Cluster mit Slurm, und die Seite zeigt Auftrag, Knoten
oder den Grund, warum er noch wartet. Der Fortschritt kommt auf beiden Wegen gleich, weil die
Plattform dieselben Dateien im gemeinsamen Ordner liest. Einrichten: Betriebshandbuch,
Abschnitt 13.

**Fortschritt.** Solange der Solver rechnet, liest die Plattform viermal je Sekunde mit:

| Datei | Neue Zeile | Kommt nach |
|-------|------------|------------|
| `.cvg` | je Iteration: grösste Restkraft und grösste Korrektur, in Prozent | `buch.fe_iteration` |
| `.sta` | je Inkrement: erreichte Modellzeit, oder «U» für einen verworfenen Versuch | `buch.fe_inkrement` |
| `.frd` | je konvergiertem Inkrement: Verschiebung, Kraft, Spannung und plastische Dehnung jedes Knotens | `buch.fe_zustand`, `buch.fe_feld` |
| Ausgabe des Solvers | je Iteration: der Knoten mit der grössten Restkraft | `buch.fe_iteration` |

Die Datenbank meldet jede neue Zeile, die Schnittstelle reicht die Meldung als Server-Sent Event
weiter, und die Seite liest den Verlauf neu. Der Balken zeigt die Modellzeit, nicht die restliche
Rechenzeit. Eine Rechnung mit einem einzigen Inkrement springt darum von 0 auf 100 %.

**Konvergenz.** CalculiX vergleicht den schlechtesten Knoten mit der Grenze, üblicherweise 0,5 %
für die Kraft und 1 % für die Verschiebung. Programme, die eine Norm über alle Knoten bilden,
geben andere Zahlen. Der Solver lockert seine Grenzen manchmal: Ob ein Inkrement konvergiert ist,
sagt nur er.

**Ende.** Nicht zu konvergieren ist ein Ergebnis, kein technischer Fehler, der Grund steht an der
Rechnung. Meldet sich ein Lauf zwei Minuten lang nicht, etwa nach einem Absturz des Rechners, gilt
sie als gescheitert.

**Ergebnisse.** Je Inkrement Kraft und Weg am oberen Ende, die grösste Vergleichsspannung nach
von Mises und die grösste plastische Dehnung. Je Schritt die Vorderseite des Stabs, verformt und
nach Spannung gefärbt, jeweils der jüngste Stand. Die Spannungen hat der Solver auf die Knoten
umgerechnet und dort gemittelt. Nicht enthalten: das Innere des Stabs als Bild. Die Dateien des
Solvers werden nach der Rechnung gelöscht.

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
| http://localhost:8080 | die Oberfläche: alles Obige ohne Befehlszeile, siehe [Oberfläche](#oberfläche) |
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
| Sensor `nachzurechnende_dateien` | alle 30 Sekunden | rechnet nach der Freigabe der installierten Version die betroffenen älteren Dateien nach, je Datei ein Lauf |
| Sensor `faellige_pruefberichte` | jede Minute | erstellt zu fertigen Dauerläufen den Prüfbericht als Entwurf, neu auch, wenn sich seine Daten geändert haben |
| Auftrag `neuberechnung` | von Hand | dasselbe in einem Lauf, falls der Sensor nicht genügt |

- **Ein Lauf je Datei, Fassung und Anstoss.** Derselbe Anstoss ergibt nie zwei Läufe. Eine
  Nachlieferung oder ein «erneut versuchen» ist ein neuer Anstoss.
- **Technische Fehler werden wiederholt,** dreimal nach 30, 60 und 120 Sekunden. Bleibt es
  beim Fehler, steht er mit Zeit und Zahl der Versuche an der Datei (`buch.datei.fehler`).
  Der Sensor versucht es dann nicht endlos weiter, sondern wartet auf einen neuen Anstoss.
- **FE-Rechnungen laufen einzeln.** Höchstens eine belegt einen der vier Plätze.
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
| pruefen | Dateien in der Quarantäne oder mit Fehler neu anstossen, über abgebrochene Läufe entscheiden, Prüfberichte erstellen, Vergleiche als Bericht ablegen, Weitergaben eintragen, FE-Rechnungen starten und abbrechen |
| fachverantwortung | Rechenvorschriften, Prüfberichte und Vergleichsberichte freigeben, Weitergaben eintragen |
| verwaltung | den Abgleich sofort auslösen |

| Weg | Liefert |
|-----|---------|
| `GET /api/anmeldung` | wie man sich anmeldet, der einzige Weg ohne Anmeldung |
| `GET /api/ich`, `/ich/handlungen` | wer angemeldet ist, mit Gruppen und Rollen, und was unter der eigenen Kennung steht |
| `GET /api/stand` | Dateien je Status, Rückstau, fehlgeschlagene Läufe, letzter Kontakt je Messrechner, liegen gebliebene `.tmp`, letzter Abgleich, belegter Speicher |
| `GET /api/stand/offen` | nur die Zahl der Dateien, die auf eine Klärung warten, für die Navigation |
| `GET /api/profillaeufe` | wie die Dauerläufe stehen, mit Regelgüte und Grenzen. Mit `versuch_id` nur der eine |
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
| `GET /api/fe-rechnungen`, `POST` ebenda, `GET …/{id}`, `POST …/{id}/abbruch` | FE-Rechnungen mit ihrem Fortschritt, eine starten (Rolle pruefen), eine abbrechen (Rolle pruefen) |
| `GET /api/vergleiche/{id}/pruefberichte`, `POST` ebenda | Fassungen des Vergleichsberichts, neue Fassung erstellen. PDF und Freigabe wie beim Prüfbericht |
| `POST /api/pruefberichte/{id}/weitergaben`, `GET /api/kunden` | eintragen, wer eine Fassung bekommen hat, bisherige Kunden |
| `GET /api/rechenvorschriften`, `POST …/freigabe` | Versionen, Freigabe |
| `GET /api/regeln` | Regeln der Klassifizierung, Signale, Umrechnungen, Klassen |
| `POST /api/liegen-geblieben/entscheid` | über eine liegen gebliebene Messung entscheiden. Mit dem Stand der Datei, den man gesehen hat. Hat sie sich seither geändert, wird der Entscheid abgelehnt |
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
| FE-Rechnungen | eine Rechnung starten und abbrechen, je Rechnung Fortschritt, Restkraft und Korrektur je Iteration, fertige Inkremente und Schritte, Kraft über Weg, Verformung und Spannung, live | FE-Rechnungen |
| Versuch und Vergleich, Weitergabe an Kunden | wer welche Fassung bekommen hat und wem die neue fehlt | Weitergabe |
| Mein Zugang (oben auf den Namen) | Kennung, Gruppen mit ihrer Rolle, eigene Handlungen mit Name und Rolle von damals | Anmeldung, Zuordnung der Rollen, Kennung neben jedem Namen |
| Rechenvorschriften | Versionen, Freigabe, betroffene Dateien, was sich je Version geändert hat. «Eine Änderung durchspielen» zeigt am Bestand, was nachzurechnen wäre, ohne etwas zu ändern | Freigabe, Neuberechnung |
| Regeln | Zuordnung der Kanäle je Messprogramm mit Fassung und Ausnahmen je Prüfstand, was keine Regel kennt, Vorschläge mit Vorschau und Freigabe, Einheiten, Klassen | Klassifizieren, Regeln pflegen |
| Architektur | Präsentation in 19 Folien: Herkunft der Daten, Knoten, Weg einer Datei, Objektspeicher, Untersuchung, Rechnung, Regelgüte, Datenbank, Freigabe, Änderung einer Rechenvorschrift, Server und Hardware, Störungen. Blättern mit Pfeiltasten, Vollbild, Zahlen aus der laufenden Anlage | |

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
- **Handbuch.** [docs/betriebshandbuch.md](betriebshandbuch.md) für die häufigsten
  Störungen.

## Fachlogik

Das Paket `fachlogik` rechnet nur. Es bekommt Zahlenreihen und gibt Kennwerte zurück, es
liest keine Dateien und kennt keine Datenbank. Seine Versionsnummer ist die Version der
Rechenvorschrift und wird mit jedem Kennwert gespeichert. Was sich zwischen zwei Versionen
geändert hat, steht in `rechnungen.py`: je Rechnung eine Kennung und die Signale, die sie
braucht.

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
Bestätigen lässt sich ein geändertes Rechenmodul oder ein anderer Wert nur, wenn auch die
Kennung der Rechnung neu ist.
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

Mehr dazu, mit Schaubildern: [docs/datenmodell.md](datenmodell.md).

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
