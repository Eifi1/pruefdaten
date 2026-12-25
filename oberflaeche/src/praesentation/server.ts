// Welche Maschine welche Dienste trägt und was sie dafür braucht, wenn man die Anlage auf
// eigene Server verteilt. In diesem Projekt läuft alles auf einem einzigen Rechner.
import type { Graph } from "./graph";

export const SERVER: Graph = {
  breite: 1330,
  hoehe: 400,
  felder: [
    { titel: "Prüffeld", x: 10, y: 10, breite: 200, hoehe: 380 },
    { titel: "Rechenzentrum", x: 280, y: 10, breite: 790, hoehe: 380 },
    { titel: "Büro und Labor", x: 1125, y: 10, breite: 200, hoehe: 380 },
  ],
  knoten: [
    { id: "messrechner", x: 25, y: 190, titel: "Messrechner", unter: "einer je Prüfstand", art: "ablauf", text: "Misst und regelt. Der Übergabedienst läuft nebenbei mit und darf die Messung nie stören. Die lokale Platte muss die Frist bis zum Löschen überbrücken, auch wenn das Netz ausfällt." },
    { id: "speicher", x: 300, y: 190, titel: "Speicherserver", unter: "Objektspeicher, S3", art: "speicher", text: "Hält alle Rohdaten mit ihren Fassungen, dazu Vorschauen, Quittungen und Prüfberichte. Hier zählen Plattenplatz, Ausfallsicherheit der Platten und ein Spiegel an einem zweiten Ort. Rechnen muss er kaum, nur Prüfsummen." },
    { id: "rechnen", x: 590, y: 300, titel: "Rechenserver", unter: "Steuerung und Plattform", art: "ablauf", text: "Hier läuft die Berechnung: höchstens vier Dateien gleichzeitig, jede in einem eigenen Prozess, dazu Dagster und der Satz der Prüfberichte. Es zählen Prozessorkerne und Arbeitsspeicher. Eine Grafikkarte nützt nichts, numpy rechnet auf dem Prozessor. Dateien liegen nur vorübergehend auf der Platte." },
    { id: "anwendung", x: 880, y: 50, titel: "Anwendungsserver", unter: "Schnittstelle, Oberfläche", art: "ablauf", text: "Liefert die Oberfläche aus, prüft die Rollen und beantwortet die Anfragen. Hier kommen auch die Meldungen des Speichers an und werden verbucht. Setzt auf Knopfdruck auch einzelne Berichte. Eine kleine Maschine genügt." },
    { id: "datenbank", x: 880, y: 300, titel: "Datenbankserver", unter: "PostgreSQL", art: "datenbank", text: "Buchführung, Kennwerte und die Läufe der Steuerung. Die Datenmenge ist klein, weil Messwerte nie hineinkommen. Dafür zählen schnelle Platten (SSD), Arbeitsspeicher und eine tägliche Sicherung." },
    { id: "anmeldung", x: 300, y: 50, titel: "Anmeldedienst", unter: "OpenID Connect", art: "ablauf", text: "Kennt die Konten und Gruppen. In einem Betrieb gibt es ihn meist schon. Erprobt ist hier nur Keycloak." },
    { id: "arbeitsplatz", x: 1140, y: 190, titel: "Arbeitsplatz", unter: "nur ein Browser", art: "mensch", text: "Zeigt die Oberfläche. Auf dem Rechner wird nichts installiert, und er erreicht weder Speicher noch Datenbank." },
  ],
  kanten: [
    { von: "messrechner", nach: "speicher", text: "S3" },
    { von: "speicher", nach: "anwendung", text: "Meldung", anstoss: true },
    { von: "speicher", nach: "rechnen", text: "Messdatei" },
    { von: "rechnen", nach: "datenbank", text: "SQL" },
    { von: "datenbank", nach: "anwendung", text: "SQL" },
    { von: "anmeldung", nach: "anwendung", text: "Schlüssel" },
    { von: "anwendung", nach: "arbeitsplatz", text: "HTTPS" },
  ],
};

/** Was eine Maschine tragen soll. Die Grössen sind Annahmen zum Anfangen, nicht erprobt. */
export const AUSSTATTUNG: { maschine: string; traegt: string; zaehlt: string; beginn: string; ausfall: string }[] = [
  { maschine: "Messrechner", traegt: "Messprogramm, Übergabedienst, Journal", zaehlt: "Platte für die Frist", beginn: "vorhanden", ausfall: "Nur dieser Prüfstand steht" },
  { maschine: "Speicherserver", traegt: "RustFS", zaehlt: "Platten, Netz", beginn: "4 Kerne, 16 GB, Platten nach Menge", ausfall: "Messrechner behalten ihre Dateien und laden später hoch" },
  { maschine: "Rechenserver", traegt: "Dagster, Plattform, Fachlogik, LuaLaTeX", zaehlt: "Kerne, Arbeitsspeicher", beginn: "8 Kerne, 16 GB, 100 GB SSD", ausfall: "Neue Dateien bleiben verbucht und warten" },
  { maschine: "Datenbankserver", traegt: "PostgreSQL 17", zaehlt: "SSD, Arbeitsspeicher, Sicherung", beginn: "4 Kerne, 16 GB, 200 GB SSD", ausfall: "Nichts wird verbucht, der Abgleich holt es nach" },
  { maschine: "Anwendungsserver", traegt: "FastAPI mit Eingang, nginx", zaehlt: "Verfügbarkeit", beginn: "2 Kerne, 4 GB", ausfall: "Keine Oberfläche, der Abgleich verbucht weiter" },
];

/** Gemessen an den simulierten Dateien: Prozessorzeit einer Untersuchung ohne Start des Laufs. */
export const CPU_S_JE_DATEI = 0.05;

export interface Bedarf {
  dateienJeTag: number;
  byteJeTag: number;
  byteJeJahr: number;
  /** Platte je Messrechner für die Frist von 14 Tagen. */
  byteJeMessrechner: number;
  cpuSekundenJeTag: number;
}

/** Was an einem Tag anfällt, wenn alle Prüfstände rund um die Uhr laufen. */
export function bedarf(pruefstaende: number, megabyte: number, taktSekunden: number): Bedarf {
  const jeStand = 86_400 / taktSekunden;
  const byteJeStand = jeStand * megabyte * 1e6;
  return {
    dateienJeTag: Math.round(pruefstaende * jeStand),
    byteJeTag: pruefstaende * byteJeStand,
    byteJeJahr: 365 * pruefstaende * byteJeStand,
    byteJeMessrechner: 14 * byteJeStand,
    cpuSekundenJeTag: pruefstaende * jeStand * CPU_S_JE_DATEI,
  };
}
