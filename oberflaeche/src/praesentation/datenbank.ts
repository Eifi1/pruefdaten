// Die Tabellen der beiden Bereiche und die Zustände einer Datei.
import type { Graph, Knoten } from "./graph";

function tabelle(id: string, x: number, y: number, unter: string, text: string): Knoten {
  return { id, x, y, titel: id, unter, art: "datenbank", text };
}

export const DATENBANK: Graph = {
  breite: 1330,
  hoehe: 540,
  felder: [
    { titel: "buch: was geschah, normalisiert", x: 10, y: 10, breite: 430, hoehe: 520 },
    { titel: "kennwerte: was herauskam, Sternschema", x: 480, y: 10, breite: 840, hoehe: 520 },
  ],
  knoten: [
    tabelle("pruefstand", 25, 60, "Name, Messprogramm", "Ein Prüfstand. Er steht auch im Schlüssel jeder Messdatei."),
    tabelle("versuch", 25, 200, "ein Dauerlauf", "Auftrag, Projekt und Prüfling stehen hier. Sie lassen sich berichtigen, ohne eine Datei anzufassen, und jede Berichtigung bleibt festgehalten."),
    tabelle("regel", 25, 440, "mit Fassungen", "Wie ein Messprogramm zu lesen ist, dazu Ausnahmen je Prüfstand. Vorgeschlagen, freigegeben und abgelöst wird mit Namen und Zeit."),
    tabelle("ereignis", 255, 60, "Status, Grund, wer", "Jeder Wechsel des Status mit Zeit, Grund und Auslöser."),
    tabelle("datei", 255, 200, "Status, Löschvermerk", "Eine Messdatei. Ihr Status hier ist die Wahrheit, die Steuerung liest ihn nur."),
    tabelle("fassung", 255, 320, "SHA-256, Grösse, Zeiten", "Jede Lieferung einer Datei. Gültig ist die mit der höchsten Nummer. Auch wann sie abgeholt und lokal gelöscht wurde."),
    tabelle("untersuchung", 255, 440, "Schritte mit Zeit", "Jeder Lauf mit dem Ende jedes Schritts und der Regel, mit der gelesen wurde."),
    tabelle("dim_messdatei", 495, 260, "gültige Fassung", "Verbindet beide Bereiche: Zu jedem Kennwert findet man die Datei, aus der er stammt."),
    tabelle("fakt_kennwert_kanal", 800, 60, "je Datei und Kanal", "Breite Tabelle: eine Spalte je Kennwert, den jeder Kanal hat."),
    tabelle("fakt_kennwert_zusatz", 800, 155, "je Datei, Kanal, Art", "Schmale Tabelle für neue und besondere Kennwerte."),
    tabelle("fakt_regelguete", 800, 250, "je Datei und Regelkreis", "Abweichung zwischen Soll und Ist."),
    tabelle("fakt_kollektiv", 800, 345, "je Zelle der Matrix", "Anzahl Schwingspiele von Klasse zu Klasse."),
    tabelle("fakt_kennwert_datei", 800, 440, "je Messdatei", "Dauer, Abtastrate, Schwingspiele, Steifigkeit, Arbeit."),
    tabelle("dim_kanal", 1130, 60, "Signal, Einheit", "Je Messgrösse gilt eine Einheit."),
    tabelle("dim_kennwertart", 1130, 155, "Name, Einheit", "Ein neuer Kennwert ist hier eine neue Zeile."),
    tabelle("dim_regelkreis", 1130, 250, "Soll und Ist", "Welche Signale ein Regelkreis vergleicht."),
    tabelle("dim_klasse", 1130, 345, "feste Grenzen", "Neue Grenzen sind eine neue Fassung mit neuen Zeilen, nie eine Änderung der alten."),
    tabelle("rechenvorschrift", 1130, 440, "Version, Freigabe", "Hält je Version Freigabe und Quelltext fest. Ihre Version steht in jeder Faktenzeile, nicht nur in dieser Tabelle."),
  ],
  kanten: [
    { von: "pruefstand", nach: "versuch" },
    { von: "pruefstand", nach: "datei" },
    { von: "versuch", nach: "datei" },
    { von: "datei", nach: "ereignis" },
    { von: "datei", nach: "fassung" },
    { von: "fassung", nach: "untersuchung" },
    { von: "regel", nach: "untersuchung" },
    { von: "datei", nach: "dim_messdatei", anstoss: true },
    ...["fakt_kennwert_kanal", "fakt_kennwert_zusatz", "fakt_regelguete", "fakt_kollektiv", "fakt_kennwert_datei"].map((nach) => ({
      von: "dim_messdatei",
      nach,
    })),
    { von: "dim_kanal", nach: "fakt_kennwert_kanal" },
    { von: "dim_kanal", nach: "fakt_kennwert_zusatz" },
    { von: "dim_kanal", nach: "fakt_kollektiv" },
    { von: "dim_kennwertart", nach: "fakt_kennwert_zusatz" },
    { von: "dim_regelkreis", nach: "fakt_regelguete" },
    { von: "dim_klasse", nach: "fakt_kollektiv" },
    { von: "rechenvorschrift", nach: "fakt_kennwert_datei" },
  ],
};

export const ZUSTAENDE: Graph = {
  breite: 1130,
  hoehe: 330,
  knoten: [
    { id: "speicher", x: 20, y: 135, titel: "Im Speicher", unter: "neue Fassung", art: "speicher", text: "Auch eine Nachlieferung kommt hier herein: gleicher Name, anderer Inhalt, neue Fassung." },
    { id: "eingegangen", x: 340, y: 135, titel: "eingegangen", unter: "wartet auf Untersuchung", art: "datenbank", text: "Verbucht und quittiert. Bei einem technischen Fehler bleibt die Datei in diesem Zustand, mit einem Vermerk daneben.", verweis: { zu: "/dateien?status=eingegangen", text: "Dateien, die warten" } },
    { id: "geprueft", x: 760, y: 15, titel: "geprüft", unter: "Kennwerte geschrieben", art: "datenbank", text: "Ganz ausgewertet. Einen halben Stand gibt es nicht.", verweis: { zu: "/dateien?status=geprueft", text: "Geprüfte Dateien" } },
    { id: "quarantaene", x: 760, y: 135, titel: "Quarantäne", unter: "mit Grund", art: "warnung", text: "Die Datei passt zu keiner Regel oder widerspricht sich. Das Labor klärt es und stösst sie neu an.", verweis: { zu: "/quarantaene", text: "Zur Quarantäne" } },
    { id: "abgebrochen", x: 760, y: 257, titel: "abgebrochen", unter: "ohne Kennwerte", art: "datenbank", text: "Ein halber Lastzyklus, den das Labor trotzdem übergeben hat. Er wird dem Versuch zugeordnet, bekommt aber keine Kennwerte: Sie würden den Verlauf verfälschen.", verweis: { zu: "/dateien?status=abgebrochen", text: "Abgebrochene Läufe" } },
  ],
  kanten: [
    { von: "speicher", nach: "eingegangen", text: "verbuchen" },
    { von: "eingegangen", nach: "geprueft", text: "ausgewertet" },
    { von: "eingegangen", nach: "quarantaene", text: "nicht lesbar", versatz: -12 },
    { von: "quarantaene", nach: "eingegangen", text: "neu anstossen", versatz: 12, anstoss: true },
    { von: "eingegangen", nach: "abgebrochen", text: "Merkmal am Objekt" },
  ],
};
