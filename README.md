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
| 2 | Simulierter Prüfstand | offen |
| 3 | Datenbank: Buchführung und Kennwerte als Migrationen | offen |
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
make umgebung-aus
```

Die Pipeline in GitHub Actions ruft dieselben Befehle auf.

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

Python 3.14 (uv), ruff, mypy, vulture, import-linter, pytest. Lokal in Docker:
PostgreSQL 17 und RustFS als Objektspeicher.
