// Wer mit wem spricht, und der Weg einer Messdatei durch dieses Bild.
import type { Graph } from "./graph";

export const ARCHITEKTUR: Graph = {
  breite: 1330,
  hoehe: 540,
  felder: [
    { titel: "Messrechner am Prüfstand", x: 10, y: 10, breite: 200, hoehe: 520 },
    { titel: "Server", x: 570, y: 10, breite: 480, hoehe: 520 },
  ],
  knoten: [
    { id: "messprogramm", x: 25, y: 50, titel: "Messprogramm", unter: "eine Datei je Lastzyklus", art: "ablauf", text: "Regelt oder erfasst den Versuch und schreibt die Signale. Hier vier erfundene Programme, jedes mit eigener Art, die Messung abzulegen." },
    { id: "ordner", x: 25, y: 170, titel: "Lokaler Ordner", unter: ".tmp, dann .tdms", art: "speicher", text: "Solange geschrieben wird, heisst die Datei .tmp. Erst das Umbenennen macht sie fertig, und das ist ein einziger Schritt des Dateisystems." },
    { id: "uebergabe", x: 25, y: 290, titel: "Übergabedienst", unter: "lädt hoch, räumt auf", art: "ablauf", text: "Bringt fertige Dateien mit Prüfsumme in den Objektspeicher und löscht sie lokal erst nach Quittung und Frist. Er kennt nur den Speicher, weder Datenbank noch Plattform.", verweis: { zu: "/", text: "Letzter Kontakt je Messrechner auf «Stand»" } },
    { id: "journal", x: 25, y: 420, titel: "Journal", unter: "SQLite, lokal", art: "datenbank", text: "Merkt sich je Datei Schlüssel, Prüfsumme, Quittung und Löschung. Daran erkennt der Dienst doppelte Lieferungen und Nachlieferungen." },
    { id: "speicher", x: 300, y: 235, hoehe: 110, titel: "Objektspeicher", unter: "S3, mit Fassungen", art: "speicher", text: "Hier liegen die Rohdaten, und zwar unverändert. Jede Lieferung ist eine eigene Fassung, Löschen setzt nur einen Vermerk. Eine falsche Prüfsumme lehnt er ab.", verweis: { zu: "/dateien", text: "Alle Messdateien" } },
    { id: "eingang", x: 590, y: 60, titel: "Eingang", unter: "nimmt Meldungen an", art: "ablauf", text: "Bekommt vom Speicher eine Meldung je neuem Objekt. Sie ist nur der Anstoss: Verbucht wird, was wirklich im Speicher liegt." },
    { id: "plattform", x: 590, y: 261, titel: "Plattform", unter: "verbucht und wertet aus", art: "ablauf", text: "Verbuchen, Abgleichen, Erkennen, Vereinheitlichen, Rechnen lassen, Schreiben. Dazu Freigaben und Prüfberichte.", verweis: { zu: "/regeln", text: "Die Regeln zum Erkennen" } },
    { id: "fachlogik", x: 590, y: 450, titel: "Fachlogik", unter: "nur numpy, mit Version", art: "ablauf", text: "Die Rechenvorschriften als eigenes Paket. Es bekommt Zahlenreihen und gibt Kennwerte zurück. Seine Version steht an jedem Kennwert.", verweis: { zu: "/rechenvorschriften", text: "Versionen und Quelltext" } },
    { id: "steuerung", x: 865, y: 450, titel: "Steuerung", unter: "Dagster", art: "ablauf", text: "Fragt die Datenbank, was wartet, und startet je Datei einen Lauf. Dazu alle 15 Minuten der Abgleich. Fällt sie aus, geht nichts verloren, die Dateien warten." },
    { id: "datenbank", x: 865, y: 235, hoehe: 110, titel: "Datenbank", unter: "PostgreSQL", art: "datenbank", text: "Zwei Bereiche: «buch» hält fest, was mit jeder Datei geschah, «kennwerte» hält die Ergebnisse als Sternschema für die Auswertung." },
    { id: "schnittstelle", x: 865, y: 60, titel: "Schnittstelle", unter: "FastAPI, setzt Rollen durch", art: "ablauf", text: "Der einzige Zugang für die Oberfläche. Sie prüft bei jeder Anfrage, wer fragt und was die Person darf. Auch Originaldateien reicht sie durch.", verweis: { zu: "/zugang", text: "Meine Rollen" } },
    { id: "oberflaeche", x: 1145, y: 60, titel: "Oberfläche", unter: "diese Anwendung", art: "ablauf", text: "Spricht nur mit der Schnittstelle. Änderungen kommen als Strom von Ereignissen, die Seiten lesen dann neu." },
    { id: "labor", x: 1145, y: 261, titel: "Labor", unter: "prüft, entscheidet, gibt frei", art: "mensch", text: "Klärt Dateien in der Quarantäne, entscheidet über abgebrochene Läufe und gibt Rechenvorschriften, Regeln und Berichte frei." },
  ],
  kanten: [
    { von: "messprogramm", nach: "ordner", text: "schreibt" },
    { von: "ordner", nach: "uebergabe", text: "liest" },
    { von: "uebergabe", nach: "journal" },
    { von: "uebergabe", nach: "speicher", text: "Messdatei", versatz: -14 },
    { von: "speicher", nach: "uebergabe", text: "Quittung", versatz: 14 },
    { von: "speicher", nach: "eingang", text: "meldet", versatz: -22, anstoss: true },
    { von: "eingang", nach: "plattform", text: "verbuche", anstoss: true },
    { von: "speicher", nach: "plattform", text: "Fassung", versatz: -14 },
    { von: "plattform", nach: "speicher", text: "Vorschau", versatz: 14 },
    { von: "plattform", nach: "fachlogik", text: "Signale", versatz: -38 },
    { von: "fachlogik", nach: "plattform", text: "Kennwerte", versatz: 38 },
    { von: "plattform", nach: "datenbank", text: "schreibt" },
    { von: "datenbank", nach: "steuerung", text: "was wartet" },
    { von: "steuerung", nach: "plattform", text: "stösst an", versatz: 16, anstoss: true },
    { von: "datenbank", nach: "schnittstelle", text: "liest" },
    { von: "schnittstelle", nach: "oberflaeche", text: "JSON" },
    { von: "oberflaeche", nach: "labor" },
  ],
};

export interface Wegschritt {
  titel: string;
  text: string;
  knoten: string[];
  kanten: string[];
}

export const WEGSCHRITTE: Wegschritt[] = [
  { titel: "Messen", text: "Das Messprogramm schreibt unter .tmp und benennt am Ende um. Vorher gilt die Datei nicht als fertig.", knoten: ["messprogramm", "ordner"], kanten: ["messprogramm>ordner"] },
  { titel: "Hochladen", text: "Der Übergabedienst rechnet die SHA-256 und lädt hoch. Passt der Inhalt nicht zur Prüfsumme, lehnt der Speicher ab.", knoten: ["ordner", "uebergabe", "journal", "speicher"], kanten: ["ordner>uebergabe", "uebergabe>journal", "uebergabe>speicher"] },
  { titel: "Melden", text: "Der Speicher meldet das neue Objekt. Geht die Meldung verloren, findet der Abgleich die Datei.", knoten: ["speicher", "eingang"], kanten: ["speicher>eingang"] },
  { titel: "Verbuchen", text: "Datei, Fassung und Ereignis stehen in der Buchführung, Status «eingegangen». Danach liegt die Quittung im Speicher.", knoten: ["eingang", "plattform", "datenbank", "speicher"], kanten: ["eingang>plattform", "plattform>datenbank", "plattform>speicher"] },
  { titel: "Anstossen", text: "Die Steuerung sieht in der Datenbank, dass die Datei wartet, und startet einen Lauf nur für sie.", knoten: ["datenbank", "steuerung", "plattform"], kanten: ["datenbank>steuerung", "steuerung>plattform"] },
  { titel: "Erkennen und vereinheitlichen", text: "Die Plattform holt die gültige Fassung, erkennt das Messprogramm am Aufbau und bringt Namen und Einheiten auf eine Form.", knoten: ["speicher", "plattform"], kanten: ["speicher>plattform"] },
  { titel: "Rechnen", text: "Die Fachlogik macht aus Zahlenreihen Kennwerte, mit einer festen Version.", knoten: ["plattform", "fachlogik"], kanten: ["plattform>fachlogik", "fachlogik>plattform"] },
  { titel: "Schreiben", text: "Versuch, Kennwerte und Status «geprüft» in einer Transaktion. Die Vorschau der Signale liegt im Speicher.", knoten: ["plattform", "datenbank", "speicher"], kanten: ["plattform>datenbank", "plattform>speicher"] },
  { titel: "Ansehen", text: "Nach der Freigabe der Rechenvorschrift sieht das Labor die Werte. Bis dahin sind sie als «nicht freigegeben» nachzusehen.", knoten: ["datenbank", "schnittstelle", "oberflaeche", "labor"], kanten: ["datenbank>schnittstelle", "schnittstelle>oberflaeche", "oberflaeche>labor"] },
  { titel: "Aufräumen", text: "Der Übergabedienst holt die Quittung und löscht die lokale Datei nach der Frist. Im Speicher bleibt sie.", knoten: ["speicher", "uebergabe", "ordner", "journal"], kanten: ["speicher>uebergabe", "uebergabe>journal"] },
];
