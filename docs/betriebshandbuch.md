# Betriebshandbuch

Für die Störungen, die am häufigsten vorkommen: woran man sie erkennt, was sie bedeuten
und was zu tun ist. Ausgangspunkt ist immer die Seite «Stand» der Oberfläche. Sie nennt zu
jeder Meldung die Rolle, an die sie geht.

| Zuständigkeit | Wer | Wofür |
|---|---|---|
| Prüfen | Labor | Quarantäne klären, über abgebrochene Läufe entscheiden |
| Fachverantwortung | Labor | Rechenvorschriften und Regeln freigeben |
| Verwaltung | Betreuung der Plattform | technische Fehler, Abgleich, Messrechner |
| IT | | Speicher, Datenbank, Server, Sicherung, Netz |

Ein Grundsatz gilt bei jeder Störung: **Rohdaten gehen nicht verloren, solange niemand von
Hand löscht.** Der Messrechner löscht erst nach der Quittung und nach einer Frist. Fällt
ein Dienst aus, warten die Dateien dort, wo sie zuletzt sicher lagen.

## 1. Ein Messrechner meldet sich nicht

**Woran man es sieht.** Stand, Tabelle «Messrechner»: letzter Kontakt älter als eine
Stunde. Meldung an die Verwaltung.

**Was es bedeutet.** Der Übergabedienst läuft nicht oder erreicht den Speicher nicht. Die
Messungen laufen weiter und bleiben auf dem Messrechner liegen.

**Was zu tun ist.**

1. Auf dem Messrechner prüfen, ob der Dienst läuft: `uebergabe <Einstellung> --einmal`
   zeigt in einer Zeile, was er tut, und nennt Fehler mit Datei.
2. Verbindung zum Speicher prüfen (Netz, Zugangsdaten in der Umgebung des Dienstes).
3. Freien Platz auf dem Messrechner prüfen. Die Tabelle «Messrechner» zeigt ihn aus dem
   letzten Lebenszeichen. Der Dienst löscht bei Platzmangel nur quittierte Dateien. Was
   nicht quittiert ist, bleibt, auch wenn die Platte voll läuft.

Nach der Behebung lädt der Dienst alles nach. Es braucht keinen Eingriff in der Plattform.

## 2. Eine Datei steht in der Quarantäne

**Woran man es sieht.** Seite «Quarantäne», mit Grund. Meldung an Prüfen.

**Was es bedeutet.** Die Datei liegt sicher im Speicher, liess sich aber nicht auswerten.
Der Grund liegt an der Datei, nicht an der Technik.

| Grund | Ursache | Was zu tun ist |
|---|---|---|
| Keine Regel passt | neues oder geändertes Messprogramm | Seite «Regeln», «Was keine Regel kennt»: vorschlagen, Vorschau ansehen, freigeben lassen (siehe [Erweitern](erweitern.md)). Die Freigabe stösst die Datei von selbst neu an |
| Mehrere Regeln passen | zwei Regeln erkennen dieselbe Datei | eine der beiden ändern, sodass sie sich unterscheiden |
| Prüfstand im Schlüssel und im Dateikopf verschieden | Datei im falschen Ordner, falsche Einstellung am Messrechner | Einstellung berichtigen, Datei vom richtigen Messrechner neu übergeben |
| Im Dateikopf fehlt der Versuch | Messung ohne Stammdaten gestartet | am Prüfstand klären, Messung mit Stammdaten wiederholen oder Datei so belassen |
| Einheit nicht bekannt | Kanal in einer Einheit, die das Verzeichnis nicht kennt | Umrechnung ergänzen, ausrollen, «Erneut verarbeiten» |
| Nicht als TDMS lesbar, Kanäle verschieden lang | beschädigte oder fremde Datei | Original am Messrechner prüfen, neu übergeben |

Eine neu übergebene Datei mit gleichem Namen wird zur neuen Fassung. Die alte bleibt im
Speicher, und der Verlauf der Datei zeigt beides.

Nach einer neuen Umrechnung: auf «Quarantäne» mit «Alle neu verarbeiten» jede Datei noch
einmal untersuchen lassen (Rolle Prüfen). Nach einer neuen Regel geschieht das mit der
Freigabe von selbst. Was weiterhin nicht passt, kommt wieder in die Quarantäne.

## 3. Ein Lauf ist fehlgeschlagen

**Woran man es sieht.** Stand, «Fehlgeschlagene Läufe», oder Seite «Quarantäne», Abschnitt
«Mit technischem Fehler». Meldung an die Verwaltung.

**Was es bedeutet.** Speicher oder Datenbank waren nicht erreichbar. Die Steuerung hat
dreimal wiederholt (nach 30, 60 und 120 Sekunden) und dann aufgehört. Die Datei steht
weiter auf «eingegangen», der Fehler mit Zeit und Zahl der Versuche steht an der Datei.

Ein Sonderfall ist «AndererQuelltext: Die Fachlogik hat sich geändert, ihre Version nicht».
Dann wurde Fachlogik ausgerollt, die an der Pipeline vorbei kam. Die Plattform rechnet mit
ihr nicht, weil die Kennwerte sonst eine Version trügen, deren Quelltext ein anderer ist.
Abhilfe: Version erhöhen, Prüfdateien bestätigen, neu ausrollen, dann erneut verarbeiten.

**Was zu tun ist.**

1. Die Ursache beheben. Der Fehlertext nennt, was nicht erreichbar war.
2. An der Datei «Erneut verarbeiten» wählen (Rolle Prüfen). Das ist ein neuer Anstoss,
   die Steuerung startet einen neuen Lauf.
3. Bei vielen Dateien: `plattform verarbeiten` verarbeitet alle eingegangenen in einem Zug.

Das Protokoll jedes Laufs steht in der Oberfläche der Steuerung (Port 3000).

## 4. Der Rückstau wächst

**Woran man es sieht.** Stand, Kachel «Rückstau» steigt über längere Zeit.

**Was es bedeutet.** Dateien gehen schneller ein, als sie ausgewertet werden, oder die
Steuerung steht.

**Was zu tun ist.**

1. Läuft der Abgleich noch? Steht unter «Abgleich» ein Lauf, der älter als eine Stunde
   ist, steht die Steuerung: Dienst neu starten. Die wartenden Dateien werden danach von
   selbst abgearbeitet.
2. Läuft sie, ist es Last. Die Zahl gleichzeitiger Läufe steht in
   `infra/steuerung/dagster.yaml` (`max_concurrent_runs`).

## 5. Eine verbuchte Datei fehlt im Speicher

**Woran man es sieht.** Meldung «verbuchte Dateien fehlen im Speicher». Die Datei trägt
einen Löschvermerk mit Zeit. Dateien, Filter «fehlt im Speicher».

**Was es bedeutet.** Jemand oder etwas hat die Datei im Speicher gelöscht. Die Buchführung
hält fest, dass es sie gab und seit wann sie fehlt. Die Kennwerte bleiben.

**Was zu tun ist.**

1. Die Seite der Datei sagt, ob nur ein Löschvermerk des Speichers obenauf liegt. Dann
   sind die Fassungen noch da: «Zurückholen» (Rolle Verwaltung) entfernt den Vermerk und
   nimmt den Löschvermerk in der Buchführung sofort zurück.
2. Sind die Fassungen weg: aus dem Spiegel am zweiten Ort zurückholen (IT).
3. Liegt die Datei noch auf dem Messrechner, lädt der Übergabedienst sie nicht von selbst
   neu, weil er sie als übergeben kennt. Datei dort kurz umbenennen und zurück: Sie gilt
   dann als neu.

## 6. Eine Messung ist liegen geblieben

**Woran man es sieht.** Stand, «Liegen gebliebene Messungen». Meldung an Prüfen.

**Was es bedeutet.** Eine vorläufige Datei (`.tmp`) hat sich seit über 24 Stunden nicht
geändert. Der Lauf ist vermutlich abgebrochen.

**Was zu tun ist.** Am Prüfstand klären, was war, und entscheiden:

- **Als abgebrochen übergeben.** Die Datei kommt in den Speicher und in die Buchführung,
  mit Status «abgebrochen». Sie bekommt eine Vorschau, aber keine Kennwerte: Ein halber
  Lastzyklus würde den Verlauf des Dauerlaufs verfälschen.
- **Verwerfen.** Der Messrechner löscht die Datei. Es bleibt die erledigte Meldung mit dem
  Namen der Person, die entschieden hat.

Der Messrechner führt den Entscheid bei seinem nächsten Durchlauf aus. Schreibt das
Messprogramm in der Zwischenzeit doch weiter oder liegt unter demselben Namen eine neue
Datei, gilt der Entscheid nicht. Meldet die Oberfläche das schon beim Entscheiden, die Seite
neu lesen und noch einmal hinsehen.

## 7. Ein Profil stockt oder hält die Regelgüte nicht

**Woran man es sieht.** Stand, Karte «Laufende Profile»: Zustand «stockt». Oder eine
Meldung an Prüfen: «stockt» mit Verweis auf den Versuch, «Lastzyklus …: kraft: R² … unter …»
mit Verweis auf die Datei, oder schon während der Messung «… läuft noch: kraft: R² …». Die Seite des Versuchs zeigt den Profillauf mit allen Lastzyklen
ausserhalb der Grenzen.

**Was es bedeutet.** Stockt: Der Messrechner hat drei Takte lang, mindestens zehn Minuten,
keinen Lastzyklus begonnen und nichts in den laufenden geschrieben, obwohl der Lauf nicht zu
Ende ist. Grenze verletzt: Der Prüfstand folgte dem Soll schlechter als erlaubt (R² unter
0.995 oder grösste Abweichung über 10 % der Soll-Amplitude, je Regelkreis im Verzeichnis
der Fachlogik).

**Was zu tun ist.**

1. Am Prüfstand nachsehen, ob der Lauf steht: Not-Aus, Störung der Regelung, Probe
   gebrochen. Ein Lauf, der sich abgebrochen hat, erscheint nach einem Tag als liegen
   gebliebene Messung (Fall 6).
2. Bei verletzter Grenze den Lastzyklus öffnen: Kennwerte und Zeitreihe zeigen Soll und Ist.
   Ob der Lauf weitergehen darf, entscheidet die Fachverantwortung. Sie kann die Grenzen
   für diesen Versuch auf der Seite des Versuchs anders setzen; jede Änderung steht unter
   «Berichtigungen».

Meldet sich der Messrechner gar nicht mehr, ist es Fall 1, nicht dieser.

## 8. Stammdaten eines Versuchs sind falsch

Auftrag, Projekt, Prüfling und die geplante Zahl der Lastzyklen kommen aus dem Dateikopf.
Stimmen sie nicht, auf der Seite des Versuchs «Stammdaten berichtigen» (Rolle Prüfen). Die
Sichten des Labors zeigen die neuen Angaben sofort, ohne neue Rechnung. Wer was wann
geändert hat, steht unter «Berichtigungen». Spätere Dateien überschreiben die Berichtigung
nicht.

## 9. Eine neue Rechenvorschrift ausrollen

1. In `fachlogik/` ändern, Version und Nummer des Moduls erhöhen, Prüfdateien neu bestätigen
   (`pruefdateien … --bestaetigen "Wer"`). Ohne neue Bestätigung schlägt die Pipeline fehl,
   auch wenn sich nur der Code ändert und kein Ergebnis. Kommentare zählen nicht.
2. Ausrollen. Ab jetzt rechnet die Plattform neue Dateien mit der neuen Version. **Das
   Labor sieht diese Werte noch nicht.**
3. Prüfen: `plattform neuberechnen` rechnet die betroffenen Dateien schon vor der Freigabe,
   sichtbar werden die Werte erst mit ihr. An einer davon unter «Vergleichen mit» die neue
   Version neben die alte stellen.
   Was eine Änderung auslösen würde, zeigt schon vorher «Eine Änderung durchspielen» auf der
   Seite «Rechenvorschriften».
   Wie die neue rechnet, steht unter «Rechenvorschriften», «Quelltext ansehen».
4. Freigeben (Rolle Fachverantwortung), Seite «Rechenvorschriften».
5. Die Steuerung rechnet die betroffenen älteren Dateien nach. Welche Rechnungen sich ändern
   und wie viele Dateien das betrifft, zeigt die Seite schon vor der Freigabe. Bis eine Datei
   nachgerechnet ist, zeigt sie die Werte der vorigen Version.
6. Prüfberichte: Ist ein betroffener, fertiger Dauerlauf ganz nachgerechnet, erstellt die
   Steuerung eine neue Fassung als Entwurf, auch wenn alle Werte gleich geblieben sind. Die
   Fachverantwortung gibt jede wieder frei. Die Seite «Änderungen» darin sagt, ob sich
   seit der letzten freigegebenen Fassung Werte geändert haben. Die bisherige bleibt unverändert erhalten.

Zwischen Schritt 2 und 4 erscheinen neu eingegangene Dateien nicht in den Sichten des
Labors. Die Freigabe sollte deshalb bald auf das Ausrollen folgen.

## 10. Sicherung und Wiederherstellung

| Was | Schutz | Wiederherstellen |
|---|---|---|
| Rohdaten im Speicher | Fassungen, Löschschutz, Spiegel an einem zweiten Ort | aus dem Spiegel (IT) |
| Buchführung | tägliche Vollsicherung der Datenbank und laufendes Protokoll (IT) | Sicherung einspielen |
| Kennwerte, Vorschauen | sind in der Sicherung, lassen sich aber neu rechnen | Abgleich und Auswertung |
| Läufe der Steuerung | eigene Datenbank, entbehrlich | neu anlegen lassen |

**Die Wiederherstellung wird geprobt,** zweimal im Jahr und nach jeder Änderung am Schema:

```bash
make sicherung                # Sicherung schreiben, mit der Zahl der Zeilen je Tabelle
make wiederherstellung-probe  # in eine leere Datenbank einspielen und vergleichen
```

**Ist die Datenbank verloren und keine Sicherung brauchbar,** lässt sich aus dem Speicher
neu aufbauen: leere Datenbank, `datenbank-migrieren`, `plattform abgleich`,
`plattform verarbeiten`, Version freigeben. Die Kennwerte sind danach dieselben, auch die
Reihenfolge der Fassungen. Verloren sind der Verlauf der Ereignisse, in der Datenbank
gepflegte Korrekturen an Auftrag und Projekt und die Zeitpunkte der Freigaben. Ein Test
prüft diesen Weg bei jedem Lauf der Pipeline.

## 11. Überwachung durch die IT

`GET /api/ueberwachung` liefert die Grössen des Stands als einzelne Zahlen:

| Grösse | Schwelle als Startwert |
|---|---|
| `messrechner_ohne_kontakt` | grösser als 0 |
| `rueckstau` | wächst über eine Stunde |
| `fehlgeschlagen` | grösser als 0 |
| `fehlt_im_speicher` | grösser als 0 |
| `letzter_abgleich_s` | grösser als 3600 |
| `belegt_byte` | nach dem Platz im Speicher |

Fachliche Meldungen (Quarantäne, liegen gebliebene Messungen) gehören nicht in die
Überwachung der IT. Sie stehen in der Oberfläche bei der Rolle Prüfen.

## 12. Ein Prüfbericht fehlt oder lässt sich nicht freigeben

**Es entsteht keiner.** Von selbst nur, wenn die geplante Zahl der Lastzyklen bekannt ist, alle
freigegebene Kennwerte haben und keine Datei mehr wartet, auch nicht auf das Nachrechnen. Die Karte
«Prüfbericht» am Versuch nennt, welche Lastzyklen fehlen. Kommen sie nicht mehr, dort
«Prüfbericht erstellen» (Rolle Prüfen): Der Bericht nennt die Lücken.

**Das Erstellen scheitert.** In Dagster steht der Lauf `pruefberichte` mit der Meldung von
LuaLaTeX. «LuaLaTeX ist hier nicht installiert»: Die Pakete fehlen (README, «Befehle»), im
Abbild sind sie enthalten. Nach dem Beheben von Hand erstellen, denn der Sensor versucht
denselben Stand nicht noch einmal.

«Die Daten der freigegebenen Fassung fehlen»: Im Speicher fehlt `daten.json` der genannten
Fassung, und ohne sie gibt es keinen Vergleich. Die IT holt sie dort aus der früheren Version
des Objekts oder aus dem Spiegel zurück.

**Die Freigabe wird abgelehnt.** Seit dem Entwurf haben sich Daten geändert, etwa durch eine
Nachlieferung oder berichtigte Stammdaten. Neue Fassung erstellen, ansehen, freigeben.

## 13. FE-Rechnungen auf einem Cluster

Voraussetzung: Slurm mit CalculiX auf den Knoten, `sbatch`, `squeue` und `scancel` auf dem Rechner
der Steuerung, und ein Ordner, den beide Seiten unter demselben Pfad sehen. Die Steuerung muss auf
beiden Seiten dasselbe Konto haben. In der Umgebung der Steuerung:

| Angabe | Bedeutung |
|--------|-----------|
| `FE_SLURM_ORDNER` | der gemeinsame Ordner. Ist er gesetzt, rechnet der Cluster |
| `FE_SLURM_OPTIONEN` | weitere Angaben für `sbatch`, etwa `--partition=lang --account=labor` |
| `FE_SOLVER` | Befehl des Solvers, sonst `ccx`. Muss vorher ein Modul geladen werden: ein eigenes Skript, das es lädt und `ccx "$@"` aufruft |

Mehrere Rechnungen gleichzeitig: `limit` bei `fe_rechnung` in `infra/steuerung/dagster.yaml`
anheben. Jede belegt einen der Plätze unter `max_concurrent_runs`, auch während sie im Cluster
wartet.

| Meldung an der Rechnung | Ursache |
|-------------------------|---------|
| «Slurm nahm den Auftrag nicht an» | Partition, Konto oder Grenze falsch, der Text von Slurm steht dabei |
| «beendet, bevor der Solver fertig war» | Zeitgrenze (eine Stunde), Ausfall des Knotens oder `scancel` |
| «Slurm antwortet nicht mehr» | fünf Minuten lang keine Antwort von `squeue` |

Stürzt der Rechner der Steuerung ab, rechnet der Auftrag im Cluster weiter, höchstens bis zur
Zeitgrenze. Er heisst `pruefdaten-fe-<Nummer>` und lässt sich mit `scancel` beenden.

Erprobt ist das mit Slurm 21.08 auf einem einzigen Rechner, nicht auf einem Cluster mit mehreren
Knoten und Netzlaufwerk. Das Abbild in `infra/dienste.Dockerfile` enthält die Befehle von Slurm
nicht. Die Tests dazu laufen nur, wenn `FE_TEST_SLURM_ORDNER` einen Ordner des Clusters nennt. In
der Pipeline richtet `infra/slurm-pipeline.sh` dafür einen Cluster aus einem Knoten ein.

## Anmeldung

**Jemand kommt hinein, sieht aber nur «Mein Zugang».** Keine Gruppe des Kontos gibt die Rolle
«lesen». Die Seite nennt alle Gruppen, die der Anmeldedienst mitschickt, und ihre Rolle. Fehlt
die richtige, gehört das Konto beim Anmeldedienst in die Gruppe. Steht sie da, aber ohne Rolle,
fehlt sie in `SCHNITTSTELLE_OIDC_ZUORDNUNG`. Danach ab- und wieder anmelden.

**Niemand kommt hinein.** Meldet die Oberfläche «Der Anmeldedienst antwortet nicht», ist er oder
der Weg dorthin gestört. Wer schon angemeldet ist, arbeitet weiter, bis der Zugang abläuft. Kommt
man vom Dienst zurück und ist trotzdem nicht angemeldet, stimmt das Token nicht mit der
Einstellung überein, meist `EMPFAENGER` oder `TOKENAUSSTELLER`. Auch eine falsch gehende Uhr
führt dazu: Mehr als 30 Sekunden Abweichung lehnt die Schnittstelle ab.

**Ein Konto wird gesperrt.** Laufende Zugänge gelten noch, bis sie ablaufen. Erneuern lässt sich
ein gesperrtes Konto nicht.

## Was hier nicht gebaut ist

Das Projekt ist ein Übungsprojekt. Die Anmeldung ist nur mit Keycloak und erfundenen Konten
erprobt, nicht mit Entra ID oder AD FS. Für einen Betrieb fehlen ausserdem: verschlüsselte
Verbindungen (https), ohne die sich die Oberfläche ausserhalb von localhost nicht anmelden kann,
die Zustellung von Meldungen per E-Mail, der Übergabedienst als Windows-Dienst, Dateien über 4 GB und der Spiegel des Speichers an einem zweiten Ort.

**Lebenszeichen und Sperrfrist.** Der Bucket führt Fassungen, und jeder Durchlauf eines
Übergabedienstes überschreibt sein Lebenszeichen. Alte Fassungen darunter löscht der
Abgleich nach einer Stunde (`LEBENSZEICHEN_BLEIBEN`). Eine Regel des Speichers löscht sie
spätestens nach einem Tag (`infra/einrichten.py`), falls der Abgleich steht. Das Aufräumen ist
nötig: RustFS 1.0.7 schreibt bei jedem Lebenszeichen die Liste aller Fassungen neu. Gemessen auf
einem ausgelasteten Entwicklungsrechner: 34 ms ohne alte Fassungen, 7 s und 5,6 s Rechenzeit
bei rund 12'800, einem Tag im Takt der Entwicklung. Fünf Prüfstände belegten so zwei bis drei
Kerne.

Braucht der Speicher viel Rechenzeit, ohne dass Messdateien ankommen, zuerst hier nachsehen:
Läuft der Abgleich, und löscht er alte Lebenszeichen («Stand», «Zuletzt …»)? Bekommen die
Messdateien einmal eine Sperrfrist für den ganzen Bucket, gilt sie auch für die Lebenszeichen,
und niemand kann mehr aufräumen. Vorher gehören Lebenszeichen, Meldungen und Vorgaben in einen eigenen Bucket ohne Fassungen.
