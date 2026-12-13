# Aufbau

## Wer mit wem spricht

```mermaid
flowchart LR
    subgraph Messrechner
        MP[Messprogramm] -->|schreibt .tmp,<br>benennt um| O[(Ordner)]
        O --> UE[Übergabedienst]
    end
    UE -->|Messdatei mit SHA-256| SP[(Objektspeicher)]
    SP -->|Quittung, Entscheid| UE
    SP -->|Meldung: neues Objekt| EI[Eingang]
    subgraph Server
        EI --> PL[Plattform]
        ST[Steuerung] -->|stösst an| PL
        PL --> FL[Fachlogik]
        SC[Schnittstelle] --> PL
    end
    PL <-->|Buchführung, Kennwerte| DB[(Datenbank)]
    PL <-->|Fassungen, Quittung, Vorschau| SP
    ST -.->|liest, was wartet| DB
    SC --> DB
    OB[Oberfläche] -->|nur /api| SC
```

Zwei Regeln halten das Bild einfach:

- **Der Messrechner spricht nur mit dem Objektspeicher.** Er kennt weder Datenbank noch
  Plattform. Quittungen und Entscheide holt er als Objekte aus dem Speicher.
- **Die Oberfläche spricht nur mit der Schnittstelle.** Sie kennt weder Datenbank noch
  Speicher. Auch eine Originaldatei reicht die Schnittstelle durch.

## Der Weg einer Messdatei

```mermaid
sequenceDiagram
    participant M as Messrechner
    participant S as Objektspeicher
    participant P as Plattform
    participant D as Datenbank
    participant T as Steuerung

    M->>M: schreibt unter .tmp, benennt am Ende um
    M->>S: lädt hoch, mit SHA-256
    Note over S: lehnt ab, wenn Inhalt<br>und Prüfsumme nicht passen
    S->>P: Meldung: neues Objekt
    P->>S: Was liegt zu diesem Schlüssel?
    P->>D: Datei, Fassung, Ereignis
    P->>S: Quittung
    T->>D: Was wartet?
    T->>P: verarbeite Datei
    P->>S: holt die gültige Fassung
    P->>P: erkennen, vereinheitlichen, rechnen
    P->>S: Vorschau
    P->>D: Versuch, Kennwerte, Status «geprüft»
    M->>S: holt die Quittung
    M->>M: löscht nach der Frist
```

Was an jedem Schritt schiefgehen kann, und was dann gilt:

| Schritt | Störung | Folge |
|---|---|---|
| Schreiben | Lauf bricht ab | `.tmp` bleibt liegen, wird nach 24 Stunden gemeldet, das Labor entscheidet |
| Hochladen | Verbindung reisst ab | Im Speicher ist nichts sichtbar, der nächste Durchlauf lädt neu |
| Hochladen | Datei unterwegs verändert | Der Speicher lehnt ab |
| Meldung | geht verloren | Der Abgleich findet die Datei, spätestens nach 15 Minuten |
| Meldung | kommt doppelt oder vertauscht | Verbucht wird der Stand des Speichers, das Ergebnis ist dasselbe |
| Verbuchen | Datenbank nicht erreichbar | Der Speicher stellt die Meldung erneut zu, sonst der Abgleich |
| Quittung | lässt sich nicht schreiben | Der Abgleich schreibt sie nach, bis dahin löscht der Messrechner nichts |
| Verarbeiten | Datei passt zu keiner Regel | Quarantäne mit Grund |
| Verarbeiten | Speicher oder Datenbank fällt aus | Drei Wiederholungen, dann Fehler an der Datei, Status bleibt «eingegangen» |
| Verarbeiten | Nachlieferung trifft währenddessen ein | Das Ergebnis wird verworfen, die neue Fassung wird verarbeitet |
| Löschen | Quittung fehlt oder gilt einer anderen Fassung | Es wird nicht gelöscht |

## Pakete und ihre Grenzen

| Ordner | Aufgabe | Darf kennen |
|---|---|---|
| `fachlogik/` | Rechenvorschriften. Bekommt Zahlenreihen, gibt Kennwerte zurück | nur numpy |
| `datenbank/` | Schema als Modell und Migrationen | kein anderes Paket |
| `plattform/` | Verbuchen, Abgleich, Klassifizieren, Auswerten, Freigabe | Fachlogik, Datenbank |
| `steuerung/` | Stösst die Plattform an, zeichnet Läufe auf | Plattform |
| `schnittstelle/` | Liest für die Oberfläche, setzt die Rollen durch | Plattform, Datenbank, Fachlogik |
| `agent/` | Übergabedienst auf dem Messrechner | kein anderes Paket |
| `simulation/` | Simulierter Prüfstand | kein anderes Paket |
| `oberflaeche/` | Oberfläche im Browser | nur die Schnittstelle |

Die Grenzen sind keine Absicht, sondern eine Prüfung: `import-linter` bricht die Pipeline
ab, wenn ein Paket eines kennt, das es nicht kennen darf. Drei Folgen davon:

- Die **Fachlogik** lässt sich ohne Dateien, Datenbank und Speicher testen und ausrollen.
  Ihre Versionsnummer ist die Version der Rechenvorschrift.
- Der **Übergabedienst** lässt sich auf einem Messrechner installieren, ohne den Rest
  mitzubringen. Was er mit der Plattform teilt, ist die Ablage im Speicher. Ein Test
  prüft, dass beide Seiten dieselbe meinen.
- **Steuerung und Schnittstelle** kennen einander nicht. Fällt die Steuerung aus, zeigt
  die Oberfläche weiter alles, und umgekehrt.

## Wo die Wahrheit steht

| Frage | Antwort steht in |
|---|---|
| Welche Messdateien gibt es, in welchen Fassungen? | Objektspeicher. Die Buchführung folgt ihm (Abgleich) |
| In welchem Stand ist eine Datei, und warum? | Buchführung (`buch`), mit jedem Ereignis |
| Welche Kennwerte gelten? | `kennwerte`, über die Sichten: gültige Fassung, zuletzt freigegebene Version |
| Was hat ein Lauf getan? | Steuerung. Entbehrlich: Der Stand ergibt sich auch ohne sie |
| Was hat der Messrechner übergeben? | Journal auf dem Messrechner. Entbehrlich: Der Speicher erkennt Doppeltes an der Prüfsumme |

## Was in der lokalen Umgebung läuft

`make umgebung` startet sechs Container:

| Dienst | Port | Was |
|---|---|---|
| `datenbank` | 5433 | PostgreSQL mit Buchführung, Kennwerten und der Datenbank der Steuerung |
| `speicher` | 9000, 9001 | RustFS, Objektspeicher mit S3-Schnittstelle und Konsole |
| `schnittstelle` | 9020 | Schnittstelle mit Eingang, Beschreibung unter `/docs` |
| `steuerung` | 3000 | Dagster mit Oberfläche |
| `oberflaeche` | 8080 | die Oberfläche hinter nginx |
| `ereignisse` | 9010 | Empfänger für die Meldungen der Test-Buckets |

Der Übergabedienst und der simulierte Prüfstand laufen ausserhalb, wie ein Messrechner.
