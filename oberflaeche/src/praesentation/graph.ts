// Schaubilder als Daten: Knoten mit Platz und Text, Kanten dazwischen. Gezeichnet werden sie
// in Schaubild.tsx.

export type KnotenArt = "ablauf" | "speicher" | "datenbank" | "daten" | "mensch" | "warnung";

export interface Knoten {
  id: string;
  x: number;
  y: number;
  titel: string;
  unter?: string;
  art: KnotenArt;
  /** Was neben dem Schaubild steht, wenn der Knoten gewählt ist. */
  text: string;
  /** Wo sich das in der Anwendung nachsehen lässt. */
  verweis?: { zu: string; text: string };
  /** Eine Formel in fester Schrittweite. */
  formel?: string;
  hoehe?: number;
}

export interface Kante {
  von: string;
  nach: string;
  text?: string;
  /** Verschiebt die Linie quer zu ihrer Richtung, wenn zwei Kanten dieselben Knoten verbinden. */
  versatz?: number;
  /** Ein Anstoss ohne Daten, gestrichelt. */
  anstoss?: boolean;
}

export interface Feld {
  titel: string;
  x: number;
  y: number;
  breite: number;
  hoehe: number;
}

export interface Graph {
  breite: number;
  hoehe: number;
  knoten: Knoten[];
  kanten: Kante[];
  felder?: Feld[];
}

export const KNOTEN_BREITE = 170;
export const KNOTEN_HOEHE = 58;

export function kantenName(k: Pick<Kante, "von" | "nach">): string {
  return `${k.von}>${k.nach}`;
}

export interface Auswahl {
  knoten: ReadonlySet<string>;
  kanten: ReadonlySet<string>;
}

/** Ein Knoten mit allem, was unmittelbar an ihm hängt. */
export function nachbarn(g: Graph, id: string): Auswahl {
  const kanten = g.kanten.filter((k) => k.von === id || k.nach === id);
  return {
    knoten: new Set([id, ...kanten.flatMap((k) => [k.von, k.nach])]),
    kanten: new Set(kanten.map(kantenName)),
  };
}

/** Ein Knoten mit allem, woraus er entsteht, und allem, was aus ihm entsteht. */
export function kette(g: Graph, id: string): Auswahl {
  const knoten = new Set([id]);
  const kanten = new Set<string>();
  for (const [her, hin] of [["nach", "von"], ["von", "nach"]] as const) {
    const offen = [id];
    const gesehen = new Set(offen);
    for (let einer = offen.pop(); einer !== undefined; einer = offen.pop()) {
      for (const k of g.kanten) {
        if (k[her] !== einer) continue;
        kanten.add(kantenName(k));
        knoten.add(k[hin]);
        if (!gesehen.has(k[hin])) {
          gesehen.add(k[hin]);
          offen.push(k[hin]);
        }
      }
    }
  }
  return { knoten, kanten };
}

/** Der Verlauf einer Kante als SVG-Pfad und die Stelle für ihre Beschriftung. */
export function verlauf(a: Knoten, b: Knoten, versatz = 0): { pfad: string; x: number; y: number } {
  const ha = a.hoehe ?? KNOTEN_HOEHE;
  const hb = b.hoehe ?? KNOTEN_HOEHE;
  const quer = Math.max(b.x - a.x, a.x - b.x) - KNOTEN_BREITE;
  if (quer > 0) {
    const rechts = b.x > a.x;
    const x1 = rechts ? a.x + KNOTEN_BREITE : a.x;
    const x2 = rechts ? b.x : b.x + KNOTEN_BREITE;
    const y1 = a.y + ha / 2 + versatz;
    const y2 = b.y + hb / 2 + versatz;
    const mitte = (x1 + x2) / 2;
    return { pfad: `M${x1},${y1} C${mitte},${y1} ${mitte},${y2} ${x2},${y2}`, x: mitte, y: (y1 + y2) / 2 };
  }
  const unten = b.y > a.y;
  const y1 = unten ? a.y + ha : a.y;
  const y2 = unten ? b.y : b.y + hb;
  const x1 = a.x + KNOTEN_BREITE / 2 + versatz;
  const x2 = b.x + KNOTEN_BREITE / 2 + versatz;
  const mitte = (y1 + y2) / 2;
  return { pfad: `M${x1},${y1} C${x1},${mitte} ${x2},${mitte} ${x2},${y2}`, x: (x1 + x2) / 2, y: mitte };
}
