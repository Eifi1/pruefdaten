// Rechnen am Kollektiv, getrennt von der Darstellung.
import type { Schemas } from "../api/client";

export type Kollektiv = Schemas["KollektivAus"];

export interface Matrix {
  /** Nummern der Klassen, die gezeigt werden, aufsteigend. */
  klassen: number[];
  /** anzahl[von][nach], mit den Nummern der Klassen als Schlüssel. */
  anzahl: Map<number, Map<number, number>>;
  groesste: number;
}

/**
 * Die Zellen als Matrix. Gefaltet zählt beide Richtungen zusammen: Zeile ist der untere
 * Wert, Spalte der obere. Die Richtung ist bei gleich grossen Schwingspielen vom Rauschen
 * bestimmt, gefaltet fällt das weg.
 */
export function matrix(kollektiv: Kollektiv, gefaltet: boolean): Matrix {
  const anzahl = new Map<number, Map<number, number>>();
  let groesste = 0;
  for (const zelle of kollektiv.zellen) {
    const von = gefaltet ? Math.min(zelle.von, zelle.nach) : zelle.von;
    const nach = gefaltet ? Math.max(zelle.von, zelle.nach) : zelle.nach;
    const zeile = anzahl.get(von) ?? new Map<number, number>();
    const summe = (zeile.get(nach) ?? 0) + zelle.anzahl;
    zeile.set(nach, summe);
    anzahl.set(von, zeile);
    groesste = Math.max(groesste, summe);
  }
  return { klassen: kollektiv.klassen.map((k) => k.nummer), anzahl, groesste };
}

/** Die Mitte einer Klasse: der Wert, für den sie steht. */
export function mitten(kollektiv: Kollektiv): Map<number, number> {
  return new Map(kollektiv.klassen.map((k) => [k.nummer, (k.untergrenze + k.obergrenze) / 2]));
}

/** Nur die Klassen, in denen etwas liegt, mit einer Klasse Rand. Sonst ist die Matrix fast leer. */
export function belegterAusschnitt(m: Matrix): number[] {
  const belegt = new Set<number>();
  for (const [von, zeile] of m.anzahl) {
    for (const nach of zeile.keys()) {
      belegt.add(von);
      belegt.add(nach);
    }
  }
  if (belegt.size === 0) return m.klassen;
  const erste = Math.min(...belegt) - 1;
  const letzte = Math.max(...belegt) + 1;
  return m.klassen.filter((nummer) => nummer >= erste && nummer <= letzte);
}

const ROLLE: Record<string, string | undefined> = { soll: "Soll", ist: "Ist" };

/** Die Signale mit Kollektiv, Ist vor Soll. */
export function mitKollektiv(regeln: Pick<Schemas["Regeln"], "signale" | "klassierungen">, gemessen: string[]) {
  const klassiert = new Set(regeln.klassierungen.map((k) => k.messgroesse));
  return regeln.signale
    .filter((s) => klassiert.has(s.messgroesse) && gemessen.includes(s.signal))
    .sort((a, b) => Number(a.rolle === "soll") - Number(b.rolle === "soll"))
    .map((s) => ({ signal: s.signal, name: [s.messgroesse, ROLLE[s.rolle ?? ""]].filter(Boolean).join(" ") }));
}
