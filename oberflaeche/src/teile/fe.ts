// Eine FE-Rechnung für die Oberfläche: wie sie steht, und der Verlauf für die Diagramme.
import { type ChipTone, log10Value } from "@eifi1/ui-kit";

import type { Schemas } from "../api/client";

export type Rechnung = Schemas["FeRechnungAus"];
export type Verlauf = Schemas["FeVerlauf"];
type Inkrement = Schemas["FeInkrementAus"];

export const FE_STATUS: Record<Rechnung["status"], { wort: string; ton: ChipTone }> = {
  wartet: { wort: "wartet", ton: "neutral" },
  rechnet: { wort: "rechnet", ton: "brand" },
  fertig: { wort: "fertig", ton: "success" },
  gescheitert: { wort: "gescheitert", ton: "danger" },
  abgebrochen: { wort: "abgebrochen", ton: "neutral" },
};

export function laeuftNoch(r: Rechnung): boolean {
  return r.status === "wartet" || r.status === "rechnet";
}

export function anteil(r: Rechnung): number {
  return Math.min(1, r.modellzeit / r.modellzeit_gesamt);
}

/** Der Solver rechnet noch an diesem Schritt, oder er ist über seine ganze Dauer konvergiert. */
export function schrittFertig(r: Rechnung, schritt: number): boolean {
  const dauer = r.modellzeit_gesamt / r.schritte;
  return r.modellzeit >= schritt * dauer - 1e-4 * dauer;
}

/** Ein Ende im Verlauf: nach welcher Iteration, und was dort endete. */
export interface Ende {
  nach: number;
  art: "inkrement" | "schritt" | "verworfen";
  inkrement: Inkrement;
}

/** Wo im Verlauf der Iterationen Inkremente und Schritte enden. */
export function enden({ rechnung, inkremente }: Pick<Verlauf, "rechnung" | "inkremente">): Ende[] {
  let nach = 0;
  return inkremente.map((inkrement, i) => {
    nach += inkrement.iterationen;
    const letztes = inkremente[i + 1] ? inkremente[i + 1].schritt > inkrement.schritt : schrittFertig(rechnung, inkrement.schritt);
    return { nach, inkrement, art: !inkrement.konvergiert ? "verworfen" : letztes ? "schritt" : "inkrement" };
  });
}

/** Je Iteration ein Punkt, die Werte als Zehnerlogarithmus für die logarithmische Achse. */
export function konvergenz(verlauf: Pick<Verlauf, "iterationen">) {
  return verlauf.iterationen.map((i) => ({
    x: i.nummer,
    restkraft: log10Value(i.restkraft_prozent),
    korrektur: log10Value(i.korrektur_prozent),
  }));
}

export type Feld = Schemas["FeFeldAus"];
type Punkt = Schemas["FePunkt"];

export const RICHTUNG = ["x", "y", "z"] as const;

/** Je konvergiertem Inkrement ein Punkt, in kN. Vor dem ersten ist der Stab unbelastet. */
export function kraftWeg({ inkremente }: Pick<Verlauf, "inkremente">) {
  const punkte = inkremente.flatMap(({ zustand }) =>
    zustand ? [{ weg: zustand.weg_mm, kraft: zustand.kraft_n / 1000 }] : [],
  );
  return punkte.length > 0 ? [{ weg: 0, kraft: 0 }, ...punkte] : [];
}

/** Rund und so, dass die grösste Verschiebung etwa 5 mm lang erscheint, nie verkleinert. */
export function ueberhoehung(punkte: Punkt[]): number {
  const groesste = Math.max(...punkte.map((p) => Math.hypot(p.ux, p.uz)));
  if (groesste === 0) return 1;
  const genau = 5 / groesste;
  const stufe = 10 ** Math.floor(Math.log10(genau));
  return Math.max(1, stufe * ([5, 2, 1].find((n) => n * stufe <= genau) ?? 1));
}

/** Die Vierecke zwischen den Knoten, verformt, mit dem Mittel der Spannung an ihren Ecken. */
export function flaechen(feld: Feld, faktor: number) {
  const { punkte, je_reihe: n } = feld;
  const ort = (p: Punkt): [number, number] => [p.z + faktor * p.uz, p.x + faktor * p.ux];
  return punkte.flatMap((_, i) => {
    if (i % n === n - 1 || i + n >= punkte.length) return [];
    const ecken = [punkte[i], punkte[i + 1], punkte[i + n + 1], punkte[i + n]];
    return [{ ecken: ecken.map(ort), spannung: ecken.reduce((summe, p) => summe + p.spannung_mpa, 0) / 4 }];
  });
}
