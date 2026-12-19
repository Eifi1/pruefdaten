// Die simulierten Prüfstände der Entwicklung (pruefdaten_simulation.pruefstaende). Sie
// gehören nicht zur Schnittstelle und stehen darum nicht in ihren Typen. Im Betrieb gibt es
// sie nicht: Dann antwortet /simulation/ nicht mit JSON, und die Oberfläche zeigt nichts.
import { useMutation, useQuery } from "@tanstack/react-query";

export interface SimulierterPruefstand {
  name: string;
  programm: string | null;
  versuch: string | null;
  letzter_lastzyklus: number | null;
  lastzyklen_geplant: number | null;
  schreibt: string | null;
  stoerfaelle: string[];
}

export interface Simulation {
  pruefstaende: SimulierterPruefstand[];
  stoerfaelle: Record<string, string>;
}

export interface Auftrag {
  pruefstand: string;
  stoerfall: string;
  anzahl: number;
  sekunden: number;
  neuer_dauerlauf: boolean;
}

export interface Angestossen {
  pruefstand: string;
  versuch: string | null;
  lastzyklen: number[];
}

/** Die Übersicht oder null, wenn es keine simulierten Prüfstände gibt. */
export async function holeSimulation(): Promise<Simulation | null> {
  // Im Betrieb liefert der Server für jeden unbekannten Weg die Seite selbst aus, als HTML
  try {
    const antwort = await fetch("/simulation/");
    if (!antwort.ok) return null;
    const inhalt = (await antwort.json()) as Partial<Simulation>;
    return Array.isArray(inhalt.pruefstaende) ? (inhalt as Simulation) : null;
  } catch {
    return null;
  }
}

/** Fragt alle zwei Sekunden: Was ein Prüfstand gerade schreibt, ändert sich schnell. */
export function useSimulation() {
  return useQuery({ queryKey: ["/simulation/"], queryFn: holeSimulation, refetchInterval: 2000, retry: false });
}

export function useStosseAn() {
  return useMutation({
    mutationFn: async (auftrag: Auftrag): Promise<Angestossen> => {
      const antwort = await fetch("/simulation/lastzyklus", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(auftrag),
      });
      const inhalt: unknown = await antwort.json().catch(() => null);
      if (!antwort.ok) {
        const detail = inhalt && typeof inhalt === "object" && "detail" in inhalt ? inhalt.detail : null;
        throw new Error(typeof detail === "string" ? detail : `Der Prüfstand antwortet mit ${antwort.status}`);
      }
      return inhalt as Angestossen;
    },
  });
}
