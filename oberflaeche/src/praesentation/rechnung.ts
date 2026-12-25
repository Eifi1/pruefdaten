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
  hoehe: 690,
  knoten: [
    { id: "temperatur", x: K1, y: 15, titel: "Temperatur Soll, Ist", unter: "°C", art: "daten", text: "Das Klima in der Kammer. Ohne Soll, wie an P1 bis P3, gibt es nur die Grundkennwerte." },
    { id: "feuchte", x: K1, y: 95, titel: "Feuchte Soll, Ist", unter: "% relative Feuchte", art: "daten", text: "Das Klima in der Kammer, geregelt wie die Temperatur." },
    { id: "druck", x: K1, y: 175, titel: "Druck Soll, Ist", unter: "bar", art: "daten", text: "Innendruck, der schwillt. Neben der Regelgüte zählt, wie oft er wie weit schwankt." },
    { id: "drehmoment", x: K1, y: 255, titel: "Drehmoment Soll, Ist", unter: "Nm", art: "daten", text: "Verdreht den Prüfling. Neben der Regelgüte zählen die Schwingspiele." },
    { id: "kraft", x: K1, y: 335, titel: "Kraft Soll, Ist", unter: "N", art: "daten", text: "Aus der Kraft entstehen die meisten Kennwerte. Hauptfrequenz, Steifigkeit und Leistung brauchen nur das Ist." },
    { id: "weg", x: K1, y: 415, titel: "Weg Soll, Ist", unter: "mm", art: "daten", text: "Wie weit sich der Prüfling bewegt. Ist der Weg geregelt, gibt es auch dafür eine Regelgüte. Die Steifigkeit braucht nur das Ist." },
    { id: "geschwindigkeit", x: K1, y: 515, titel: "Geschwindigkeit", unter: "mm/s", art: "daten", text: "Nur P1 und P2 messen sie. Sonst gibt es weder Leistung noch Arbeit, ersatzweise abgeleitet wird nichts." },
    { id: "jeder", x: K1, y: 615, titel: "Jeder Kanal", unter: "auch die Leistung", art: "daten", text: "Alle gemessenen Kanäle und die berechnete Leistung." },
    { id: "regelguete", x: K2, y: 95, titel: "Regelgüte", unter: "je Paar aus Soll und Ist", art: "ablauf", text: "Wie gut der Istwert dem Sollwert folgt, für jedes Paar einzeln. Bei konstantem Sollwert bleibt R² leer. Die nächste Folie zeigt Beispiele.", formel: "R² = 1 − Σ(ist − soll)² / Σ(soll − Mittel(soll))²" },
    { id: "umkehrpunkte", x: K2, y: 215, titel: "Umkehrpunkte", unter: "mit Hysterese", art: "ablauf", text: "Eine Umkehr zählt erst, wenn das Signal um mehr als eine Klassenbreite zurückgelaufen ist: 1000 N, 50 Nm oder 10 bar. So zählt Rauschen nicht mit." },
    { id: "hauptfrequenz", x: K2, y: 315, titel: "Hauptfrequenz", unter: "Fourier", art: "ablauf", text: "Die stärkste Frequenz der Kraft, ohne den Mittelwert. Die Auflösung ist der Kehrwert der Dauer.", formel: "f = argmax |FFT(kraft − Mittel(kraft))|" },
    { id: "steifigkeit", x: K2, y: 415, titel: "Steifigkeit", unter: "Ausgleichsgerade", art: "ablauf", text: "Steigung der Geraden durch alle Punkte von Kraft über Weg. Sinkt sie über den Dauerlauf, altert der Prüfling.", formel: "kraft ≈ c · weg + b,  Kennwert ist c in N/mm" },
    { id: "leistung", x: K2, y: 515, titel: "Leistung", unter: "berechneter Kanal", art: "ablauf", text: "Wert für Wert aus Kraft und Geschwindigkeit. Danach ein Kanal wie jeder andere.", formel: "P = kraft · geschwindigkeit / 1000  in W" },
    { id: "grundkennwerte", x: K2, y: 615, titel: "Grundkennwerte", unter: "je Kanal", art: "ablauf", text: "Minimum, Maximum, Mittelwert und Anzahl der Werte." },
    { id: "schwingspiele", x: K3, y: 215, titel: "Schwingspiele", unter: "Rainflow, vier Punkte", art: "ablauf", text: "Zählt geschlossene Schleifen im Signal, jede mit «von» und «nach». Die Folie «Schwingspiele zählen» zeigt es an einem Beispiel." },
    { id: "arbeit", x: K3, y: 515, titel: "Arbeit", unter: "Summe der Leistung", art: "ablauf", text: "Die Arbeit über die ganze Messdatei.", formel: "W = Σ P / Abtastrate  in J" },
    { id: "kollektiv", x: K4, y: 215, titel: "Kollektiv", unter: "feste Klassen", art: "ablauf", text: "Zählt die Schwingspiele je Klasse von und Klasse nach. Die Grenzen sind fest, darum lassen sich die Kollektive aller Lastzyklen addieren." },
    { id: "f_regelguete", x: K5, y: 95, titel: "fakt_regelguete", unter: "MAE, RMSE, grösste, R²", art: "datenbank", text: "Eine Zeile je Messdatei und Regelkreis. Dagegen prüft die Profillaufüberwachung ihre Grenzen." },
    { id: "f_kollektiv", x: K5, y: 215, titel: "fakt_kollektiv", unter: "Matrix von und nach", art: "datenbank", text: "Eine Zeile je Zelle der Matrix: Messdatei, Kanal, Klasse von, Klasse nach, Anzahl." },
    { id: "f_zusatz", x: K5, y: 315, titel: "fakt_kennwert_zusatz", unter: "ein Wert je Zeile", art: "datenbank", text: "Schmale Tabelle für besondere Kennwerte. Ein neuer braucht nur eine neue Zeile in dim_kennwertart, keine Migration." },
    { id: "f_datei", x: K5, y: 435, titel: "fakt_kennwert_datei", unter: "ein Satz je Messdatei", art: "datenbank", text: "Dauer, Abtastrate, Anzahl Schwingspiele der Kraft, Steifigkeit und Arbeit." },
    { id: "f_kanal", x: K5, y: 615, titel: "fakt_kennwert_kanal", unter: "ein Satz je Kanal", art: "datenbank", text: "Minimum, Maximum, Mittelwert und Anzahl Werte je Messdatei und Kanal." },
  ],
  kanten: [
    ...["temperatur", "feuchte", "druck", "drehmoment", "kraft", "weg"].map((von) => ({ von, nach: "regelguete" })),
    ...["druck", "drehmoment", "kraft"].map((von) => ({ von, nach: "umkehrpunkte" })),
    { von: "kraft", nach: "hauptfrequenz" },
    { von: "kraft", nach: "steifigkeit" },
    { von: "weg", nach: "steifigkeit" },
    { von: "kraft", nach: "leistung" },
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
