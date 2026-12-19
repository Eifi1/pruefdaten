// Die simulierten Prüfstände der Entwicklung (pruefdaten_simulation.pruefstaende). Sie
// gehören nicht zur Schnittstelle und stehen darum nicht in ihren Typen. Im Betrieb gibt es
// sie nicht: Dann antwortet /simulation/ nicht mit JSON, und die Oberfläche zeigt nichts.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export interface SimulierterPruefstand {
  name: string;
  programm: string | null;
  versuch: string | null;
  letzter_lastzyklus: number | null;
  lastzyklen_geplant: number | null;
  schreibt: string | null;
  /** Ein Dauerlauf läuft bis zu diesem Lastzyklus */
  laeuft_bis: number | null;
  /** Hält nach dem laufenden Lastzyklus an */
  haelt_an: boolean;
  stoerfaelle: string[];
}

export interface Simulation {
  pruefstaende: SimulierterPruefstand[];
  stoerfaelle: Record<string, string>;
}

export interface Auftrag {
  pruefstand: string;
  stoerfall: string;
  /** Der Störfall gilt erst ab diesem Lastzyklus, sonst für alle */
  stoerfall_ab: number | null;
  anzahl: number;
  /** Statt anzahl: alle Lastzyklen bis zur geplanten Länge des Dauerlaufs */
  bis_zum_ende: boolean;
  sekunden: number;
  /** Pause zwischen zwei Lastzyklen in Sekunden */
  pause_s: number;
  neuer_dauerlauf: boolean;
  /** Die geplante Länge eines neuen Dauerlaufs */
  lastzyklen_geplant: number;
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

async function schicke<T>(weg: string, inhalt: unknown): Promise<T> {
  const antwort = await fetch(weg, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(inhalt),
  });
  const zurueck: unknown = await antwort.json().catch(() => null);
  if (!antwort.ok) {
    const detail = zurueck && typeof zurueck === "object" && "detail" in zurueck ? zurueck.detail : null;
    throw new Error(typeof detail === "string" ? detail : `Der Prüfstand antwortet mit ${antwort.status}`);
  }
  return zurueck as T;
}

export function useStosseAn() {
  const zwischenspeicher = useQueryClient();
  return useMutation({
    mutationFn: (auftrag: Auftrag) => schicke<Angestossen>("/simulation/lastzyklus", auftrag),
    onSettled: () => zwischenspeicher.invalidateQueries({ queryKey: ["/simulation/"] }),
  });
}

/** Hält einen Dauerlauf nach dem Lastzyklus an, den er gerade schreibt. */
export function useHalteAn() {
  const zwischenspeicher = useQueryClient();
  return useMutation({
    mutationFn: (pruefstand: string) => schicke<SimulierterPruefstand>("/simulation/anhalten", { pruefstand }),
    onSettled: () => zwischenspeicher.invalidateQueries({ queryKey: ["/simulation/"] }),
  });
}
