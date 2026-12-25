// Beispiele für Soll und Ist. Mittelwert, Amplitude und Fehler des Reglers sind die des
// simulierten Prüfstände, hier ohne Rauschen gerechnet: Kraft von P1 (simulation/…/modell.py),
// alles andere von P5 (simulation/…/mehrgroessen.py).
export interface Beispiel {
  name: string;
  einheit: string;
  mittel: number;
  amplitude: number;
  /** Was das Signal über einen Lastzyklus tut. */
  profil: string;
  inDatei: string;
  kollektiv: string;
}

const SCHWINGT = "schwingt mit 2 Hz";
const KLIMA = "ein Durchgang je Lastzyklus";
export const BEISPIELE: Beispiel[] = [
  { name: "Kraft", einheit: "N", mittel: 0, amplitude: 6000, profil: SCHWINGT, inDatei: "N oder kN", kollektiv: "Klassen von 1000 N" },
  { name: "Weg", einheit: "mm", mittel: 0, amplitude: 0.2, profil: SCHWINGT, inDatei: "mm", kollektiv: "keines" },
  { name: "Drehmoment", einheit: "Nm", mittel: 0, amplitude: 400, profil: SCHWINGT, inDatei: "N·m", kollektiv: "Klassen von 50 Nm" },
  { name: "Druck", einheit: "bar", mittel: 100, amplitude: 80, profil: SCHWINGT, inDatei: "MPa", kollektiv: "Klassen von 10 bar" },
  { name: "Temperatur", einheit: "°C", mittel: 40, amplitude: 30, profil: KLIMA, inDatei: "degC", kollektiv: "keines" },
  { name: "Feuchte", einheit: "%", mittel: 60, amplitude: 25, profil: KLIMA, inDatei: "%RH", kollektiv: "keines" },
];

export const GRENZE = { r2: 0.995, abweichung: 0.1 };
const JE_PERIODE = 200;

/** Zwei Perioden Soll und Ist. Mit Fehler verliert der Regler Amplitude und hinkt nach. */
export function sollIst(b: Beispiel, fehler: number): { soll: number[]; ist: number[] } {
  const winkel = Array.from({ length: 2 * JE_PERIODE }, (_, i) => (2 * Math.PI * i) / JE_PERIODE);
  return {
    soll: winkel.map((w) => b.mittel + b.amplitude * Math.sin(w)),
    ist: winkel.map((w) => b.mittel + (0.99 - fehler) * b.amplitude * Math.sin(w - 0.03 - 3 * fehler)),
  };
}

export interface Guete {
  mae: number;
  rmse: number;
  groesste: number;
  r2: number;
}

/** Wie regelguete() in der Fachlogik. */
export function guete(soll: number[], ist: number[]): Guete {
  const abweichung = ist.map((w, i) => w - soll[i]);
  const mittel = soll.reduce((a, w) => a + w, 0) / soll.length;
  const quadrate = abweichung.reduce((a, w) => a + w * w, 0);
  return {
    mae: abweichung.reduce((a, w) => a + Math.abs(w), 0) / soll.length,
    rmse: Math.sqrt(quadrate / soll.length),
    groesste: Math.max(...abweichung.map(Math.abs)),
    r2: 1 - quadrate / soll.reduce((a, w) => a + (w - mittel) ** 2, 0),
  };
}
