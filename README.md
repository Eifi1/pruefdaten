# pruefdaten

Übungsprojekt: Messdateien von Prüfständen sicher ablegen und zu jeder Datei Kennwerte
berechnen, die sich über Prüfstände, Versuche und Zeit vergleichen lassen.
Alle Daten sind synthetisch und werden vom Projekt selbst erzeugt.

Dieser Zweig baut das frühere Lakehouse-Beispiel um. Der alte Stand mit Spark und Iceberg
liegt unter dem Tag `lakehouse-uebung`.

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

## Stand

| Nr. | Schritt | Stand |
|-----|---------|-------|
| 1 | Gerüst: Pakete, Prüfbefehl, Pipeline, lokale Umgebung, Speicherprüfung | fertig |
| 2 | Simulierter Prüfstand: Lastzyklen als Messdateien, Störfälle | fertig |
| 3 | Datenbank: Buchführung und Kennwerte als Migrationen | fertig |
| 4 | Fachlogik: Rechenvorschriften mit Prüfdateien | offen |
| 5 | Übergabedienst für den Messrechner | offen |
| 6 | Plattform: Verbuchen, Klassifizieren, Auswerten | offen |
| 7 | Steuerung der Schritte | offen |
| 8 | Schnittstelle | offen |
| 9 | Oberfläche | offen |
| 10 | Betrieb: Meldungen, Sicherung, Handbuch | offen |
| 11 | Dokumentation | offen |

## Aufbau

| Ordner | Aufgabe | Darf kennen |
|--------|---------|-------------|
| `fachlogik/` | Rechenvorschriften für Kennwerte | nur numpy |
| `plattform/` | Verbuchen, Klassifizieren, Auswerten | Fachlogik, Datenbank |
| `agent/` | Übergabedienst auf dem Messrechner | kein anderes Paket |
| `datenbank/` | Schema als Migrationen | kein anderes Paket |
| `simulation/` | Simulierter Prüfstand, schreibt TDMS-Dateien | kein anderes Paket |
| `infra/` | Lokale Umgebung und Speicherprüfung | |

Jeder Ordner ist ein eigenes Python-Paket und lässt sich einzeln bauen. Die Grenzen
zwischen den Paketen prüft die Pipeline.

## Ausführen

Voraussetzungen: [uv](https://docs.astral.sh/uv/), Docker, make.

```bash
make pruefen            # Format, Linting, Typen, toter Code, Paketgrenzen, Tests
make umgebung           # Datenbank, Objektspeicher und Empfänger für dessen Meldungen
make speicherpruefung   # prüft den Objektspeicher gegen die Anforderungen
make migrieren          # Schema der lokalen Datenbank auf den neuesten Stand
make datenbanktests     # Migrationen hin und zurück, Bedingungen, Sichten
make umgebung-aus
uv run daten-erzeugen   # drei Prüfstände schreiben je fünf Lastzyklen nach daten/messrechner
```

Die Pipeline in GitHub Actions ruft dieselben Befehle auf.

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
Prüfstand, Auftrag, Projekt, Versuch, Prüfling, Nummer des Lastzyklus und Startzeit.

Störfälle auf Abruf, mit denen Übergabedienst und Plattform umgehen müssen:

```bash
uv run daten-erzeugen --stoerfall abbruch         # .tmp-Datei bleibt liegen
uv run daten-erzeugen --stoerfall nachlieferung   # gleicher Name, anderer Inhalt
uv run daten-erzeugen --stoerfall doppelt         # gleicher Name, gleicher Inhalt
uv run daten-erzeugen --stoerfall unbekannt       # Messprogramm ohne Regel
uv run daten-erzeugen --stoerfall kanal-fehlt     # Lastzyklus ohne Temperatur
uv run daten-erzeugen --von 6 --bis 8 --tempo 1   # Dauerlauf fortsetzen, langsam schreiben
```

Gleiche Eingabe ergibt dieselben Dateien, Byte für Byte.

## Datenbank

Das Schema entsteht nur aus Migrationen (Alembic). Angewendete Migrationen werden nie
geändert, Umbauten laufen in zwei Schritten: erst erweitern, später abbauen.

**Bereich `buch`: Buchführung der Messdateien, normalisiert.** Hier wird laufend
geschrieben und geändert, jede Tatsache steht an genau einer Stelle.

| Tabelle | Eine Zeile ist |
|---------|----------------|
| `pruefstand` | ein Prüfstand |
| `versuch` | ein Dauerlauf mit Auftrag, Projekt und Prüfling |
| `datei` | eine Messdatei mit Status und Löschvermerk |
| `fassung` | eine Lieferung dieser Datei mit Prüfsumme und Grösse |
| `ereignis` | eine Statusänderung mit Zeit und Grund |

**Bereich `kennwerte`: Sternschema für die Auswertung.** Die Fakten zeigen direkt auf
flache Dimensionen. Die Tabellen sind nach Körnung getrennt, nicht nach Kennwertart.

| Faktentabelle | Eine Zeile ist | Inhalt |
|---------------|----------------|--------|
| `fakt_kennwert_kanal` (breit) | Messdatei und Kanal | Minimum, Maximum, Mittelwert |
| `fakt_kennwert_zusatz` (schmal) | Messdatei, Kanal und Kennwertart | neue und besondere Kennwerte |
| `fakt_kennwert_datei` | Messdatei | Kennwerte aus mehreren Kanälen |
| `fakt_regelguete` (breit) | Messdatei und Regelkreis | Abweichung zwischen Soll und Ist |
| `fakt_kollektiv` | Messdatei, Kanal und Klasse | Anzahl Schwingspiele je Klasse |

Dimensionen: Prüfstand, Versuch, Messdatei, Kanal, Kennwertart, Regelkreis, Klasse, Datum.
Sie werden ohne Historisierung geführt. Die Fakten zeigen auf künstliche Schlüssel, damit
eine Historisierung später ohne Umbau der Fakten dazukommen kann.

Jede Faktenzeile trägt die Fassung der Messdatei und die Version der Rechenvorschrift. Neu
gerechnete Werte kommen dazu, alte bleiben. Die Sichten `sicht_kennwerte`,
`sicht_regelguete` und `sicht_kollektiv` zeigen je Messdatei nur die gültige Fassung und
davon die zuletzt freigegebene Version. Nach einer Nachlieferung zeigen sie nichts, bis die
neue Fassung ausgewertet ist.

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

Python 3.14 (uv), SQLAlchemy 2, Alembic, psycopg 3, ruff, mypy, vulture, import-linter,
pytest. Lokal in Docker:
PostgreSQL 17 und RustFS als Objektspeicher.
