// Aus welchen Signalen welcher Kennwert entsteht. Entspricht auswerten() in der Fachlogik.
import { zurStelle } from "../teile/stelle";
import type { Graph, Knoten } from "./graph";

const [K1, K2, K3, K4, K5] = [20, 300, 580, 860, 1140];

/** Eine Rechnung verweist auf ihre Stelle im Quelltext der installierten Version. */
export function mitQuelltext(g: Graph, version: string): Graph {
  const verweis = (k: Knoten) =>
    k.art === "ablauf"
      ? { zu: zurStelle(version, k.id), text: `Quelltext in Version ${version}` }
      : k.verweis;
  return { ...g, knoten: g.knoten.map((k) => ({ ...k, verweis: verweis(k) })) };
}

export const RECHNUNG: Graph = {
  breite: 1330,
  hoehe: 560,
  knoten: [
    { id: "kraft_soll", x: K1, y: 15, titel: "Kraft Soll", unter: "N", art: "daten", text: "Was der Regler erreichen soll." },
    { id: "kraft_ist", x: K1, y: 150, titel: "Kraft Ist", unter: "N", art: "daten", text: "Was am Prüfling gemessen wurde. Aus diesem Signal entstehen die meisten Kennwerte." },
    { id: "weg", x: K1, y: 285, titel: "Weg", unter: "mm", art: "daten", text: "Wie weit sich der Prüfling verformt." },
    { id: "geschwindigkeit", x: K1, y: 385, titel: "Geschwindigkeit", unter: "mm/s", art: "daten", text: "Fehlt bei DuraLab. Dann gibt es weder Leistung noch Arbeit, ersatzweise abgeleitet wird nichts." },
    { id: "jeder", x: K1, y: 490, titel: "Jeder Kanal", unter: "auch Temperatur, Leistung", art: "daten", text: "Alle gemessenen Kanäle und die berechnete Leistung." },
    { id: "regelguete", x: K2, y: 15, titel: "Regelgüte", unter: "Ist gegen Soll", art: "ablauf", text: "Wie gut der Istwert dem Sollwert folgt. Bei konstantem Sollwert bleibt R² leer.", formel: "R² = 1 − Σ(ist − soll)² / Σ(soll − Mittel(soll))²" },
    { id: "umkehrpunkte", x: K2, y: 105, titel: "Umkehrpunkte", unter: "mit Hysterese", art: "ablauf", text: "Eine Umkehr zählt erst, wenn das Signal um mehr als eine Klassenbreite (1000 N) zurückgelaufen ist. So zählt Rauschen nicht mit." },
    { id: "hauptfrequenz", x: K2, y: 195, titel: "Hauptfrequenz", unter: "Fourier", art: "ablauf", text: "Die stärkste Frequenz der Kraft, ohne den Mittelwert. Die Auflösung ist der Kehrwert der Dauer.", formel: "f = argmax |FFT(kraft − Mittel(kraft))|" },
    { id: "steifigkeit", x: K2, y: 285, titel: "Steifigkeit", unter: "Ausgleichsgerade", art: "ablauf", text: "Steigung der Geraden durch alle Punkte von Kraft über Weg. Sinkt sie über den Dauerlauf, altert der Prüfling.", formel: "kraft ≈ c · weg + b,  Kennwert ist c in N/mm" },
    { id: "leistung", x: K2, y: 385, titel: "Leistung", unter: "berechneter Kanal", art: "ablauf", text: "Wert für Wert aus Kraft und Geschwindigkeit. Danach ein Kanal wie jeder andere.", formel: "P = kraft · geschwindigkeit / 1000  in W" },
    { id: "grundkennwerte", x: K2, y: 490, titel: "Grundkennwerte", unter: "je Kanal", art: "ablauf", text: "Minimum, Maximum, Mittelwert und Anzahl der Werte." },
    { id: "schwingspiele", x: K3, y: 105, titel: "Schwingspiele", unter: "Rainflow, vier Punkte", art: "ablauf", text: "Zählt geschlossene Schleifen im Signal, jede mit «von» und «nach». Die nächste Folie zeigt es an einem Beispiel." },
    { id: "arbeit", x: K3, y: 385, titel: "Arbeit", unter: "Summe der Leistung", art: "ablauf", text: "Die Arbeit über die ganze Messdatei.", formel: "W = Σ P / Abtastrate  in J" },
    { id: "kollektiv", x: K4, y: 105, titel: "Kollektiv", unter: "feste Klassen", art: "ablauf", text: "Zählt die Schwingspiele je Klasse von und Klasse nach. Die Grenzen sind fest, darum lassen sich die Kollektive aller Lastzyklen addieren." },
    { id: "f_regelguete", x: K5, y: 15, titel: "fakt_regelguete", unter: "MAE, RMSE, grösste, R²", art: "datenbank", text: "Eine Zeile je Messdatei und Regelkreis. Dagegen prüft die Profillaufüberwachung ihre Grenzen." },
    { id: "f_kollektiv", x: K5, y: 105, titel: "fakt_kollektiv", unter: "Matrix von und nach", art: "datenbank", text: "Eine Zeile je Zelle der Matrix: Messdatei, Kanal, Klasse von, Klasse nach, Anzahl." },
    { id: "f_zusatz", x: K5, y: 195, titel: "fakt_kennwert_zusatz", unter: "ein Wert je Zeile", art: "datenbank", text: "Schmale Tabelle für besondere Kennwerte. Ein neuer braucht nur eine neue Zeile in dim_kennwertart, keine Migration." },
    { id: "f_datei", x: K5, y: 320, titel: "fakt_kennwert_datei", unter: "ein Satz je Messdatei", art: "datenbank", text: "Dauer, Abtastrate, Anzahl Schwingspiele, Steifigkeit und Arbeit." },
    { id: "f_kanal", x: K5, y: 490, titel: "fakt_kennwert_kanal", unter: "ein Satz je Kanal", art: "datenbank", text: "Minimum, Maximum, Mittelwert und Anzahl Werte je Messdatei und Kanal." },
  ],
  kanten: [
    { von: "kraft_soll", nach: "regelguete" },
    { von: "kraft_ist", nach: "regelguete" },
    { von: "kraft_soll", nach: "umkehrpunkte" },
    { von: "kraft_ist", nach: "umkehrpunkte" },
    { von: "kraft_ist", nach: "hauptfrequenz" },
    { von: "kraft_ist", nach: "steifigkeit" },
    { von: "weg", nach: "steifigkeit" },
    { von: "kraft_ist", nach: "leistung" },
    { von: "geschwindigkeit", nach: "leistung" },
    { von: "jeder", nach: "grundkennwerte" },
    { von: "umkehrpunkte", nach: "schwingspiele" },
    { von: "schwingspiele", nach: "kollektiv" },
    { von: "leistung", nach: "arbeit" },
    { von: "regelguete", nach: "f_regelguete" },
    { von: "kollektiv", nach: "f_kollektiv" },
    { von: "kollektiv", nach: "f_datei" },
    { von: "hauptfrequenz", nach: "f_zusatz" },
    { von: "steifigkeit", nach: "f_datei" },
    { von: "arbeit", nach: "f_datei" },
    { von: "grundkennwerte", nach: "f_kanal" },
  ],
};
