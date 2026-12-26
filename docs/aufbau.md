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
| Rückweg | Bericht oder Lebenszeichen eines Messrechners ist nicht lesbar | Der Bericht gilt als verbucht, mit dem Fehler in `buch.bericht`. Das Lebenszeichen ist auf «Stand» als nicht lesbar markiert. Alles andere läuft weiter |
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
| `simulation/` | Simulierter Prüfstand | nur den Übergabedienst |
| `oberflaeche/` | Oberfläche im Browser | nur die Schnittstelle |

Die Grenzen sind keine Absicht, sondern eine Prüfung: `import-linter` bricht die Pipeline
ab, wenn ein Paket eines kennt, das es nicht kennen darf. Drei Folgen davon:

- Die **Fachlogik** lässt sich ohne Dateien, Datenbank und Speicher testen und ausrollen.
  Ihre Versionsnummer ist die Version der Rechenvorschrift. Beim ersten Rechnen mit einer
  Version hält die Plattform deren Quelltext fest (`kennwerte.rechenvorschrift`), dazu, wo
  darin welcher Kennwert entsteht. Die Oberfläche zeigt ihn je Version, und jeder Kennwert
  einer Datei verweist auf seine Stelle. Je Version gibt es genau einen Code: Die
  Prüfdateien halten seinen Fingerabdruck fest (ohne Kommentare), und die Plattform rechnet
  nicht, wenn der installierte vom festgehaltenen abweicht. Dazu hält sie je Rechnung eine
  Kennung und die nötigen Signale fest. Nach einer Freigabe rechnet sie damit nur die
  Dateien nach, die eine geänderte Rechnung betrifft.
- Der **Übergabedienst** lässt sich auf einem Messrechner installieren, ohne den Rest
  mitzubringen. Was er mit der Plattform teilt, ist die Ablage im Speicher. Ein Test
  prüft, dass beide Seiten dieselbe meinen.
- **Was der Betrieb zeigt, rechnet die Plattform** (`plattform/…/betrieb/`): Zustand und
  voraussichtliches Ende der Dauerläufe, Lebenszeichen der Messrechner, Meldungen. Die
  Schnittstelle prüft Rollen, fragt ab und reicht weiter. Gezählt wird in der Datenbank, die
  Regeln selbst sind Funktionen ohne Datenbank und so auch getestet.
- **Steuerung und Schnittstelle** kennen einander nicht. Fällt die Steuerung aus, zeigt
  die Oberfläche weiter alles, und umgekehrt.
- **Die Oberfläche ist live.** Jede Änderung an Dateien, Fassungen, Ereignissen,
  Versuchen, Abgleichen, Rechenvorschriften und Kennwerten meldet die Datenbank selbst
  (Migration 0008, `NOTIFY`), gleich ob Steuerung oder Schnittstelle sie geschrieben hat. Die
  Schnittstelle hört mit einer einzigen Verbindung darauf und reicht jede Meldung über
  `/api/aenderungen` als Server-Sent Event weiter. Die Oberfläche liest dann neu, was zu
  sehen ist, und zeigt oben «Live». Bricht der Strom ab, fragen die Seiten wieder alle
  10 Sekunden. Der Kontakt der Messrechner und liegen gebliebene Messungen stehen im
  Speicher statt in der Datenbank. Ihn meldet der Speicher selbst, und die Oberfläche liest
  dann höchstens alle 5 Sekunden neu, und nur, was die Messrechner betrifft. Empfang und Anzeige kommen aus
  dem ui-kit (`useEventStream`, `LiveStatus`).
- **Der Weg jeder Datei ist zu sehen**, in neun Schritten vom Messen bis zum Löschen auf
  dem Messrechner: auf der Seite der Datei mit Zeiten, in der Dateiliste als Punkte. Die
  Schnittstelle liefert dazu je Datei die Zeiten der gültigen Fassung (`weg`).
- **Die Untersuchung zeigt ihre Schritte.** Jeder Lauf steht in `buch.untersuchung`: Beim
  Beginn kommt eine Zeile dazu, am Ende tragen Ergebnis und Zeiten von Erkennen,
  Vereinheitlichen und Rechnen sowie der Schritt, in dem er anhielt. Die Oberfläche sieht so,
  ob eine Datei gerade untersucht wird oder auf die Steuerung wartet, und wo genau sie in
  die Quarantäne ging. Ein Lauf ohne Ende nach einer halben Stunde gilt als hängend.
- **Profillaufüberwachung.** Je Versuch zeigt die Schnittstelle, wie sein Dauerlauf steht
  (`/api/profillaeufe`): läuft, stockt, beendet oder ruht, Lastzyklus von geplanten (aus dem
  Dateikopf), Takt und voraussichtliches Ende. Live ist der Lastzyklus, den der Messrechner
  gerade schreibt: Sein Lebenszeichen nennt die vorläufigen Dateien mit Grösse und letzter
  Änderung, der Speicher meldet jedes Lebenszeichen, und die Oberfläche schätzt den Anteil
  aus der Grösse fertiger Lastzyklen. Die Regelgüte jedes fertigen Lastzyklus wird gegen
  Grenzen je Regelkreis geprüft (R², grösste Abweichung als Anteil der Soll-Amplitude), aus
  der jüngsten Rechnung, auch vor der Freigabe. Schon während der Messung liest der
  Übergabedienst mit: Die Plattform legt je Prüfstand eine Vorgabe ab (`vorgaben/`, welche
  Kanäle Soll und Ist sind, aus den Regeln des Messprogramms), der Dienst liest bei jedem
  Durchlauf nur die neuen Werte der vorläufigen Datei und schickt R² und Abweichung über
  alles bisher Geschriebene mit dem Lebenszeichen. Die Grenzen prüft die Plattform. Ein Test
  über die Paketgrenzen stellt sicher, dass Mitlesen und Auswertung am Ende dasselbe rechnen. Stockt ein Lauf oder verletzt sein jüngster
  Lastzyklus eine Grenze, geht eine Meldung an Prüfen.
- **Der Prüfbericht hat zwei Hälften.** Zuerst werden die Daten gesammelt, aus einem einzigen
  Stand der Datenbank, und als JSON abgelegt. Daraus und aus einer Vorlage (Jinja2) entsteht
  TeX, LuaLaTeX setzt das PDF. Die Freigabe setzt genau das TeX des Entwurfs noch einmal, nur
  Name und Zeit kommen dazu: Freigegeben wird, was angesehen wurde, auch wenn die Vorlage
  inzwischen eine andere ist. Text aus Daten wird immer maskiert, und LuaLaTeX darf keine
  Befehle ausführen.
- **Der Rückweg kommt als Bericht.** Was der Übergabedienst abgeholt, gelöscht oder wieder
  vorgefunden hat, legt er nach dem Durchlauf als Bericht unter `berichte/` ab. Bis das
  gelingt, steht es in seinem Journal. Der Speicher meldet den Bericht an den Eingang, der
  ihn an den Fassungen verbucht (`abgeholt_am`, `lokal_geloescht_am` mit Grund). Jeder
  Bericht zählt einmal (`buch.bericht`). Kommen zwei in falscher Reihenfolge, entscheidet
  die Zeit der Ereignisse. Geht eine Meldung verloren, holt der Abgleich den Bericht nach.
  Den Zustand des Messrechners trägt das Lebenszeichen: wie viele Dateien noch lokal
  liegen, wie viele auf eine Quittung warten, freier Platz, Aufbewahrungsfrist.

## Wo die Wahrheit steht

| Frage | Antwort steht in |
|---|---|
| Welche Messdateien gibt es, in welchen Fassungen? | Objektspeicher. Die Buchführung folgt ihm (Abgleich) |
| In welchem Stand ist eine Datei, und warum? | Buchführung (`buch`), mit jedem Ereignis |
| Welche Kennwerte gelten? | `kennwerte`, über die Sichten: gültige Fassung, zuletzt freigegebene Version |
| Was hat ein Lauf getan? | Steuerung. Entbehrlich: Der Stand ergibt sich auch ohne sie |
| Was hat der Messrechner übergeben? | Journal auf dem Messrechner. Entbehrlich: Der Speicher erkennt Doppeltes an der Prüfsumme |

## Was lokal läuft

Zum Entwickeln startet `make entwicklung` die Dienste als Prozesse, ohne Container
(`infra/entwicklung.py`). Die Datenbank ist der lokale PostgreSQL 17, der ohnehin läuft.

| Dienst | Port | Was |
|---|---|---|
| PostgreSQL | 5432 | Buchführung, Kennwerte und die Datenbank der Steuerung |
| `speicher` | 9000, 9001 | RustFS aus `.werkzeuge/`, die Daten in `daten/speicher` |
| `schnittstelle` | 9020 | Schnittstelle mit Eingang, startet bei jeder Änderung am Code neu |
| `steuerung` | 3000 | Dagster mit Oberfläche, Arbeitsordner `daten/steuerung` |
| `oberflaeche` | 8080 | Vite, lädt bei jeder Änderung neu und reicht `/api` an die Schnittstelle |
| `ereignisse` | 9010 | Empfänger für die Meldungen der Test-Buckets |

Der Speicher meldet an Schnittstelle und Empfänger und startet deshalb nach ihnen. Neuer
Code der Steuerung wirkt nach «Reload definitions» in Dagster.

`make umgebung` startet dieselben Dienste als sechs Container, so wie sie ausgeliefert
werden (`infra/compose.yaml`). Dort hat die Datenbank einen eigenen Container auf Port 5433,
und die Oberfläche kommt fertig gebaut hinter nginx. Die Pipeline prüft damit.

Der Übergabedienst und der simulierte Prüfstand laufen ausserhalb, wie ein Messrechner.
