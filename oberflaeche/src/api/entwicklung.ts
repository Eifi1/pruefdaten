// Der Wechsel zwischen den erfundenen Personen in der lokalen Entwicklung. Der Weg steht nicht
// in den Typen der Schnittstelle, weil es ihn sonst nirgends gibt: Dann kommt null.
import { useQuery } from "@tanstack/react-query";

export interface Zugang {
  name: string;
  rollen: string[];
  kennwort: string;
}

const ZULETZT = "pruefdaten-entwicklung-person";

export async function holePersonen(): Promise<Zugang[] | null> {
  if (!import.meta.env.DEV) return null;
  try {
    const antwort = await fetch("/api/entwicklung/personen");
    const inhalt: unknown = antwort.ok ? await antwort.json() : null;
    return Array.isArray(inhalt) && inhalt.length > 0 ? (inhalt as Zugang[]) : null;
  } catch {
    return null;
  }
}

export function usePersonen(): Zugang[] | null {
  const personen = useQuery({
    queryKey: ["/api/entwicklung/personen"],
    queryFn: holePersonen,
    enabled: import.meta.env.DEV,
    staleTime: Infinity,
  });
  return personen.data ?? null;
}

/** Was eine Person mehr darf als lesen. Lesen darf jede. */
export function rolleVon(p: Zugang): string {
  return p.rollen.filter((r) => r !== "lesen").join(", ") || "nur lesen";
}

export function merkePerson(p: Zugang): void {
  localStorage.setItem(ZULETZT, p.name);
}

/** Als wer die Entwicklung startet: wie zuletzt, sonst wer prüfen darf. */
export function startPerson(personen: Zugang[]): Zugang {
  return (
    personen.find((p) => p.name === localStorage.getItem(ZULETZT)) ??
    personen.find((p) => p.rollen.includes("pruefen")) ??
    personen[0]
  );
}
