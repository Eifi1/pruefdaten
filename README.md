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
uv run daten-erzeugen --stoerfall unbekannt             # vier Prüfstände schreiben je fünf Lastzyklen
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
| http://localhost:8080/architektur | Präsentation: Architektur und Weg der Dateien und Daten, zum Durchblättern |
| http://localhost:3000 | Steuerung: jeder Lauf mit Protokoll |
| http://localhost:9020/docs | Beschreibung der Schnittstelle |
| http://localhost:9001/rustfs/console/ | Konsole des Objektspeichers |

Dieselben Adressen gelten für die Umgebung in Containern (`make umgebung`), mit der die
Pipeline prüft. Dort zeigt die Oberfläche den Stand des letzten Baus.

## Dokumentation

| Dokument | Inhalt |
|----------|--------|
| [docs/aufbau.md](docs/aufbau.md) | wer mit wem spricht, der Weg einer Messdatei, was bei welcher Störung gilt |
| [docs/bausteine.md](docs/bausteine.md) | jeder Baustein im Einzelnen: Prüfstand, Übergabedienst, Plattform, Steuerung, Schnittstelle mit Rollen, Oberfläche, Fachlogik, Datenbank |
| [docs/datenmodell.md](docs/datenmodell.md) | Buchführung, Sternschema, Sichten und ihre Regel |
| [docs/entscheide.md](docs/entscheide.md) | was festgelegt wurde und warum, mit den Alternativen |
| [docs/erweitern.md](docs/erweitern.md) | neues Messprogramm, neuer Kennwert, neue Rechenvorschrift, Schemaänderung |
| [docs/betriebshandbuch.md](docs/betriebshandbuch.md) | die häufigsten Störungen: woran man sie sieht, was zu tun ist |
| [docs/aufzeichnung.md](docs/aufzeichnung.md) | was eine Aufzeichnung auf dem Messrechner können muss, falls es noch keine gibt |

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
| `simulation/` | Simulierter Prüfstand, schreibt TDMS-Dateien | nur den Übergabedienst |
| `infra/` | Lokale Umgebung und Speicherprüfung | |

Jeder Ordner bis auf `oberflaeche/` und `infra/` ist ein eigenes Python-Paket und lässt sich
einzeln bauen. Die Grenzen zwischen den Paketen prüft die Pipeline.

## Befehle

Alle Befehle. Für die Oberfläche braucht es zusätzlich Node.

```bash
make pruefen            # Format, Linting, Typen, toter Code, Paketgrenzen, Umfang der Dateien, Tests
make umfang-nachfuehren # grosse Datei verkleinert: den neuen Stand festhalten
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
uv run daten-erzeugen   # vier Prüfstände schreiben je fünf Lastzyklen nach daten/messrechner
```

Speicherprüfung, Datenbanktests, Umgebungstests und Sicherung laufen gegen die laufende
Entwicklung. Gegen die Container: `make UMGEBUNG=docker datenbanktests` und so weiter. Die
Pipeline in GitHub Actions ruft dieselben Befehle auf, mit den Containern.

Die Tests laufen auf allen Kernen gleichzeitig. Einzeln, etwa zur Fehlersuche: `make PROZESSE=0
umgebungstests`. Datenbank- und Umgebungstests legen je Test eine eigene Datenbank und einen
eigenen Bucket an und räumen sie weg.

**Dateien bleiben klein.** Eine Datei darf höchstens 400 Zeilen und 25 Funktionen haben. Was beim
Einführen darüber lag, steht mit seinem Stand in `infra/umfang.json` und darf nur kleiner werden.

**Prüfberichte** setzt LuaLaTeX. Ohne die Pakete läuft alles andere, nur das Erstellen meldet
dann, dass LuaLaTeX fehlt:

```bash
sudo apt-get install --no-install-recommends fonts-texgyre texlive-lang-german \
    texlive-latex-recommended texlive-luatex texlive-pictures
```

**FE-Rechnungen** löst CalculiX. Ohne das Programm scheitert nur die Rechnung, mit dieser Meldung:

```bash
sudo apt-get install --no-install-recommends calculix-ccx
```

## Werkzeuge

| Bereich | Werkzeuge |
|---------|-----------|
| Python 3.14 | uv, numpy, npTDMS, SQLAlchemy 2, Alembic, psycopg 3, boto3, FastAPI, Dagster |
| Prüfen | ruff, mypy (strict), vulture, import-linter, pytest (parallel mit xdist), pip-audit |
| Oberfläche | React 19, TypeScript, Vite, Tailwind, `@eifi1/ui-kit`, vitest, oxlint |
| Lokale Entwicklung | Prozesse mit Neuladen (uvicorn, Vite), PostgreSQL 17, RustFS |
| FE-Rechnungen | CalculiX |
| Umgebung in Containern | Docker Compose, PostgreSQL 17, RustFS, nginx |
| Pipeline | GitHub Actions, ruft dieselben `make`-Befehle auf wie lokal |

| Tests | Brauchen |
|-------|----------|
| `make pruefen` | nichts |
| `make oberflaeche` | Node |
| `make speicherpruefung`, `datenbanktests`, `umgebungstests` | die laufende Entwicklung oder Umgebung |

## Lizenz

[MIT](LICENSE)
