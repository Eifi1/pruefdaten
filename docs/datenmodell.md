# Datenmodell

Zwei Bereiche in einer Datenbank, mit verschiedenem Zweck und deshalb verschiedener Form.
Das Schema entsteht nur aus Migrationen (`datenbank/…/migrationen/versions`). Ein Test
prüft, dass Modell und Migrationen dasselbe Schema ergeben, ein zweiter spielt jede
Migration hin, zurück und wieder hin.

## `buch`: Buchführung, normalisiert

Hier wird laufend geschrieben und geändert. Jede Tatsache steht an genau einer Stelle.

```mermaid
erDiagram
    pruefstand ||--o{ versuch : hat
    pruefstand ||--o{ datei : liefert
    versuch ||--o{ datei : besteht_aus
    datei ||--|{ fassung : hat
    datei ||--o{ ereignis : erlebt

    pruefstand {
        bigint id PK
        string name UK
        string messprogramm
    }
    versuch {
        bigint id PK
        string name
        string auftrag
        string projekt
        string pruefling
        int lastzyklen_geplant
    }
    datei {
        bigint id PK
        string schluessel UK
        int lastzyklus
        timestamptz startzeit
        string status
        string quarantaene_grund
        bool deleted
        timestamptz deleted_at
        string fehler
        int fehlversuche
    }
    fassung {
        bigint id PK
        int nummer
        string speicher_fassung
        string sha256
        bigint groesse_byte
        bool abgebrochen
        timestamptz fertig_am
        timestamptz quittiert_am
        timestamptz abgeholt_am
        timestamptz lokal_geloescht_am
        string lokal_geloescht_grund
    }
    ereignis {
        bigint id PK
        timestamptz zeit
        string status_alt
        string status_neu
        string grund
        string wer
    }
```

Dazu `buch.abgleich`: je Lauf des Abgleichs eine Zeile mit dem, was er gefunden hat. Und
`buch.bericht`: je verbuchtem Bericht eines Übergabedienstes eine Zeile, damit keiner
doppelt zählt. Liess er sich nicht lesen, steht in `fehler`, warum. Und `buch.untersuchung`: je Lauf der Untersuchung einer Fassung eine Zeile
mit Beginn, dem Ende jedes Schritts (laden, erkennen, vereinheitlichen, rechnen), dem
Ergebnis und, wo er anhielt, dem Schritt und Grund. Ein Lauf ohne Ende läuft noch. Dazu `buch.versuch_aenderung` (jede Berichtigung am Versuch
aus der Oberfläche, mit Zeit, Person, vorher und nachher) und `buch.grenze` (eigene Grenzen
der Regelgüte je Versuch und Regelkreis; ohne gilt das Verzeichnis der Fachlogik).

Und `buch.pruefbericht`: je Fassung eines Prüfberichts eine Zeile mit Versuch, Nummer,
Version der Vorlage, wer ihn erstellt und wer ihn freigegeben hat, dazu die SHA-256 des
freigegebenen PDF. `grundlage` ist eine Prüfsumme über alles, worauf der Inhalt beruht:
Stammdaten, Grenzen, Dateien mit Fassung und Version, Dateien ohne Kennwerte. Weicht sie vom
heutigen Stand ab, ist der Bericht überholt.

- **Status** einer Datei: `eingegangen`, `geprueft`, `quarantaene`, `abgebrochen`. Jeder
  Wechsel ist ein Ereignis mit Zeit, Grund und Auslöser.
- **Löschvermerk** (`deleted`, `deleted_at`): Fehlt die Rohdatei im Speicher, bleibt
  sichtbar, dass es sie gab und seit wann sie fehlt. Der Status bleibt daneben stehen.
- **Fassung**: Jede Lieferung einer Datei. Gültig ist die mit der höchsten Nummer.
  Prüfsumme und Grösse stehen an der Fassung, nicht an der Datei. Ebenso, seit wann sie
  fertig auf dem Messrechner lag (`fertig_am`, vom Übergabedienst), und der Rückweg, wie
  der Übergabedienst ihn berichtet: wann er die Quittung abgeholt und wann er die Datei
  lokal gelöscht hat, nach der Frist (`frist`) oder früher wegen Platzmangel
  (`platzmangel`).
- **Fehler**: der letzte technische Fehler beim Verarbeiten. Kein Status, sondern ein
  Vermerk daneben: An der Datei liegt es nicht.
- **Auftrag, Projekt, Prüfling** stehen am Versuch und lassen sich dort korrigieren, ohne
  eine Datei anzufassen. Im Schlüssel des Speichers stehen nur Prüfstand und Datum.

**FE-Rechnungen** stehen für sich, ohne Bezug zu einer Messdatei. `buch.fe_rechnung`: was gerechnet
wird, wer es wollte und wie es steht. `buch.fe_iteration` und `buch.fe_inkrement`: der Verlauf, wie
ihn der Solver während der Rechnung meldet, je Rechnung fortlaufend nummeriert. `buch.fe_zustand`:
zu jedem konvergierten Inkrement Kraft, Weg und Höchstwerte. `buch.fe_feld`: je Schritt Verformung
und Spannung auf einer Seitenfläche, nur der jüngste Stand.

## `kennwerte`: Sternschema

Hier wird ausgewertet. Die Fakten zeigen direkt auf flache Dimensionen, eine Abfrage
kommt mit einem Schritt je Dimension aus.

```mermaid
erDiagram
    dim_messdatei ||--o{ fakt_kennwert_datei : ""
    dim_messdatei ||--o{ fakt_kennwert_kanal : ""
    dim_messdatei ||--o{ fakt_kennwert_zusatz : ""
    dim_messdatei ||--o{ fakt_regelguete : ""
    dim_messdatei ||--o{ fakt_kollektiv : ""
    dim_kanal ||--o{ fakt_kennwert_kanal : ""
    dim_kanal ||--o{ fakt_kennwert_zusatz : ""
    dim_kanal ||--o{ fakt_kollektiv : ""
    dim_kennwertart ||--o{ fakt_kennwert_zusatz : ""
    dim_regelkreis ||--o{ fakt_regelguete : ""
    dim_klasse ||--o{ fakt_kollektiv : "von und nach"
    rechenvorschrift ||--o{ fakt_kennwert_datei : version
```

Jede Faktentabelle zeigt ausserdem auf `dim_pruefstand`, `dim_versuch` und `dim_datum`.

| Faktentabelle | Eine Zeile ist | Form |
|---|---|---|
| `fakt_kennwert_kanal` | Messdatei und Kanal: Minimum, Maximum, Mittelwert, Anzahl | breit |
| `fakt_kennwert_zusatz` | Messdatei, Kanal und Kennwertart: ein Wert | schmal |
| `fakt_kennwert_datei` | Messdatei: Dauer, Abtastrate, Schwingspiele, Steifigkeit, Arbeit | breit |
| `fakt_regelguete` | Messdatei und Regelkreis: MAE, RMSE, grösste Abweichung, R² | breit |
| `fakt_kollektiv` | Messdatei, Kanal, Klasse von, Klasse nach: Anzahl Schwingspiele | Matrix |

**Breit und schmal.** Was jeder Kanal hat, steht breit: eine Spalte je Kennwert, mit Typ
und ohne Verbund. Ein neuer oder seltener Kennwert kommt in die schmale Tabelle: eine
neue Zeile in `dim_kennwertart`, keine Migration.

**Fassung und Version in jedem Schlüssel.** Jede Zeile trägt die Fassung der Messdatei und
die Version der Rechenvorschrift. Neu gerechnete Werte kommen dazu, alte bleiben. So lässt
sich jede frühere Rechnung nachsehen und mit der neuen vergleichen. `rechenvorschrift` hält
je Version auch ihren Quelltext fest (`quelltext`, `stellen`, `quelltext_am`), beim ersten
Rechnen und danach unverändert (Migration 0014), und in `rechnungen` je Rechnung Kennung und
nötige Signale (Migration 0022).

**Regeln mit Fassungen.** `buch.regel` hält je Messprogramm die Grundregel und je Prüfstand
die Ausnahmen, jede als Fassung mit Stand (vorschlag, freigegeben, abgeloest, verworfen),
Person und Zeit. Zwei eindeutige Indizes sorgen dafür, dass Fassungsnummern sich nicht
wiederholen und je Programm und Prüfstand höchstens eine Fassung gilt. Jede Untersuchung
nennt die Regel und die Ausnahme, mit denen sie las (`regel_id`, `ausnahme_id`), jede
Fassung einer Datei ihren Aufbau (`aufbau`: Dateikopf, Gruppen, Kanäle). Aus dem Aufbau
liest die Vorschau einen Vorschlag an alten Dateien, ohne sie zu laden (Migration 0016).

**Künstliche Schlüssel, keine Historisierung.** Die Fakten zeigen auf künstliche Schlüssel
und nie auf Namen. Die Dimensionen werden überschrieben, wenn sich eine Eigenschaft ändert
(Typ 1). Eine Historisierung (Typ 2: mehrere Zeilen je Prüfstand mit Gültigkeit) liesse
sich später einführen, ohne die Fakten umzubauen.

**Klassen sind fest.** Kollektive lassen sich nur addieren, wenn alle mit denselben Grenzen
gezählt wurden. Neue Grenzen sind eine neue Fassung der Grenzen mit neuen Zeilen in
`dim_klasse`, nie eine Änderung der alten.

## Sichten: was das Labor sieht

| Sicht | Zeigt |
|---|---|
| `sicht_kennwerte` | je Messdatei, Kanal und Kennwert einen Wert mit Einheit, breit und schmal zusammengeführt |
| `sicht_messdatei` | je Messdatei Dauer, Abtastrate, Schwingspiele, Steifigkeit, Arbeit |
| `sicht_regelguete` | je Messdatei und Regelkreis die Regelgüte |
| `sicht_kollektiv` | je Zelle von, nach, Schwingbreite, Mittelwert, Richtung, Anzahl |

Alle vier wenden dieselbe Regel an:

1. nur die **gültige Fassung** der Messdatei (`dim_messdatei.gueltige_fassung`),
2. davon die Kennwerte der **zuletzt freigegebenen Version**, mit der diese Datei
   gerechnet ist.

Daraus folgt, was in den Tests steht: Nach einer Nachlieferung zeigt die Sicht für diese
Datei nichts, bis die neue Fassung ausgewertet ist. Eine nicht freigegebene Version ist
unsichtbar. Nach einer Freigabe zeigt eine noch nicht nachgerechnete Datei weiter die
Werte der vorigen Version, und eine nicht betroffene behält sie. `sicht_gueltig` nennt je
Messdatei Fassung und Version, die gelten, und alle vier richten sich danach. Was eine
Datei zeigt, stammt so immer aus einer einzigen Version. Einen Kennwert, den die neue nicht
mehr hat, zeigen sie nicht mehr.

Jede Sicht trägt am Ende `datei_id` und `versuch_id`. Damit findet man zu jedem Kennwert
die Datei, aus der er stammt, mit Fassung, Prüfsumme und Version.

```sql
-- Steifigkeit über einen Dauerlauf: der Prüfling altert
SELECT lastzyklus, steifigkeit_n_je_mm
FROM kennwerte.sicht_messdatei
WHERE versuch = 'P1-V001'
ORDER BY lastzyklus;

-- Kollektiv eines Dauerlaufs, ohne Richtung
SELECT least(von, nach) AS unten, greatest(von, nach) AS oben, sum(anzahl_schwingspiele)
FROM kennwerte.sicht_kollektiv
WHERE versuch = 'P1-V001' AND signal = 'kraft_ist'
GROUP BY 1, 2;
```
