// Vom Anlass bis zum nachgerechneten Kennwert: wie eine Änderung am Programm ins Labor kommt.
import { type Graph, kantenName } from "./graph";

export const AENDERUNG: Graph = {
  breite: 1180,
  hoehe: 410,
  felder: [
    { titel: "Anlass", x: 10, y: 10, breite: 200, hoehe: 255 },
    { titel: "Entwicklung, auf einem eigenen Branch", x: 255, y: 10, breite: 920, hoehe: 255 },
    { titel: "Betrieb und Labor", x: 10, y: 285, breite: 1165, hoehe: 115 },
  ],
  knoten: [
    { id: "neu", x: 25, y: 45, titel: "Neue Rechnung", unter: "Feature", art: "mensch", text: "" },
    { id: "fehler", x: 25, y: 115, titel: "Falsche Rechnung", unter: "Bug", art: "warnung", text: "" },
    { id: "anderes", x: 25, y: 185, titel: "Übrige Anwendung", unter: "Feature oder Bug", art: "mensch", text: "" },
    { id: "code", x: 270, y: 115, titel: "Test und Code", unter: "im Repository", art: "ablauf", text: "" },
    { id: "version", x: 510, y: 45, titel: "Version erhöhen", unter: "dazu Nummer des Moduls", art: "ablauf", text: "" },
    { id: "bestaetigen", x: 750, y: 45, titel: "Prüfdateien", unter: "mit Namen bestätigen", art: "mensch", text: "" },
    { id: "pipeline", x: 990, y: 115, titel: "Pipeline", unter: "Pull Request nach main", art: "ablauf", text: "" },
    { id: "ausrollen", x: 990, y: 325, titel: "Ausrollen", unter: "neue Dateien damit", art: "ablauf", text: "" },
    { id: "vergleichen", x: 750, y: 325, titel: "Vergleichen", unter: "alt neben neu", art: "mensch", text: "" },
    { id: "freigeben", x: 510, y: 325, titel: "Freigeben", unter: "Fachverantwortung", art: "mensch", text: "" },
    { id: "nachrechnen", x: 270, y: 325, titel: "Nachrechnen", unter: "nur betroffene Dateien", art: "ablauf", text: "" },
    { id: "bericht", x: 25, y: 325, titel: "Prüfbericht", unter: "neue Fassung", art: "mensch", text: "" },
  ],
  kanten: [
    { von: "neu", nach: "code" },
    { von: "fehler", nach: "code" },
    { von: "anderes", nach: "code" },
    { von: "code", nach: "version" },
    { von: "version", nach: "bestaetigen" },
    { von: "bestaetigen", nach: "pipeline" },
    { von: "code", nach: "pipeline", text: "keine Rechnung geändert" },
    { von: "pipeline", nach: "code", text: "schlägt an: nachbessern", versatz: 22, anstoss: true },
    { von: "pipeline", nach: "ausrollen", text: "grün" },
    { von: "ausrollen", nach: "vergleichen" },
    { von: "vergleichen", nach: "freigeben" },
    { von: "freigeben", nach: "nachrechnen" },
    { von: "nachrechnen", nach: "bericht" },
  ],
};

export interface Fall {
  name: string;
  text: string;
  /** Die Knoten in der Reihenfolge, in der die Änderung sie durchläuft. */
  weg: string[];
  schritte: [schritt: string, was: string][];
  /** Womit das Durchspielen am Bestand beginnt. */
  rechnung?: string;
}

export const FEHLER = "regelguete/druck";
const BIS_ZUM_BERICHT = ["code", "version", "bestaetigen", "pipeline", "ausrollen", "vergleichen", "freigeben", "nachrechnen", "bericht"];

export const FAELLE: Fall[] = [
  {
    name: "Neue Rechnung",
    text: "Das Labor braucht einen Kennwert, den es noch nicht gibt.",
    rechnung: "regelguete/feuchte",
    weg: ["neu", ...BIS_ZUM_BERICHT],
    schritte: [
      ["Test und Code", "Eine reine Funktion in der Fachlogik, mit einem Test, den man von Hand nachrechnen kann. Eingetragen wird auch, welche Signale sie braucht."],
      ["Version und Prüfdateien", "Neue Version der Fachlogik. Die Kennwerte der Prüfdateien werden angesehen und mit Namen bestätigt."],
      ["Pipeline", "Ohne neue Version und Bestätigung schlägt sie an. Nach main kommt nur, was grün ist."],
      ["Ausrollen, vergleichen", "Neue Dateien rechnet die Plattform mit der neuen Version. Ihre Kennwerte sieht das Labor erst nach der Freigabe."],
      ["Freigeben, nachrechnen", "Ältere Dateien mit den nötigen Signalen bekommen den neuen Kennwert dazu. Alle anderen bleiben, wie sie sind."],
      ["Prüfbericht", "Betroffene fertige Dauerläufe bekommen einen neuen Entwurf. Die freigegebene Fassung bleibt erhalten."],
    ],
  },
  {
    name: "Falsche Rechnung",
    text: "Ein Kennwert stimmt nicht. Die Rohdaten sind unverändert da, darum lässt er sich berichtigen.",
    rechnung: FEHLER,
    weg: ["fehler", ...BIS_ZUM_BERICHT],
    schritte: [
      ["Test und Code", "Zuerst ein Test, der den Fehler zeigt und scheitert. Dann die Berichtigung, mit der er besteht."],
      ["Version und Prüfdateien", "Neue Version, dazu eine höhere Nummer für das geänderte Rechenmodul. Daran erkennt die Plattform, was nachzurechnen ist."],
      ["Pipeline", "Weicht eine Prüfdatei ab, muss jemand den neuen Wert bestätigen. Still ändert sich kein Ergebnis, das die Prüfdateien abdecken."],
      ["Ausrollen, vergleichen", "An einer betroffenen Datei stehen alter und neuer Wert nebeneinander. Bis zur Freigabe gilt der falsche weiter, darum nicht warten."],
      ["Freigeben, nachrechnen", "Dateien mit den Signalen dieser Rechnung werden nachgerechnet. Der alte Wert bleibt mit seiner Version nachlesbar."],
      ["Prüfbericht", "Der neue Entwurf zeigt, welche Werte sich geändert haben. An der Weitergabe steht, welchem Kunden die neue Fassung fehlt."],
    ],
  },
  {
    name: "Übrige Anwendung",
    text: "Eine Seite, eine Störung oder ein Dienst, aber keine Rechnung. Der Weg ist kürzer, denn kein Kennwert ändert sich.",
    weg: ["anderes", "code", "pipeline", "ausrollen"],
    schritte: [
      ["Test und Code", "Bei einem Fehler zuerst der Test, der ihn zeigt. Bei etwas Neuem Code und Test zusammen."],
      ["Pipeline", "Dieselben Prüfungen wie sonst, dazu der ganze Weg einer Messdatei in Containern."],
      ["Ausrollen", "Danach gilt die Änderung für alle. Es braucht keine Freigabe durch das Labor, und nichts wird nachgerechnet."],
    ],
  },
];

/** Die Knoten des Falls und die Kanten dazwischen. */
export function auswahlZu(fall: Fall) {
  return {
    knoten: new Set(fall.weg),
    kanten: new Set(fall.weg.slice(1).map((nach, i) => kantenName({ von: fall.weg[i], nach }))),
  };
}
