// Die Abfragen der Seiten. Der Weg ist zugleich der Schlüssel im Zwischenspeicher.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { schicke } from "./client";
import { abstandMs, useLiveZustand } from "./live";
import { type Anfrage, lesen } from "./wege";

/** Liest etwas von der Schnittstelle, ohne Anfrage nichts. `alleSekunden` fragt regelmässig
 *  neu, solange keine Live-Aktualisierung steht (siehe live.ts). */
export function useAbfrage<T>(anfrage: Anfrage<T> | null, wie: { alleSekunden?: number } = {}) {
  const live = useLiveZustand() === "live";
  return useQuery({
    queryKey: [anfrage?.weg ?? null, anfrage?.suche ?? {}],
    queryFn: () => schicke(anfrage as Anfrage<T>),
    enabled: anfrage !== null,
    refetchInterval: abstandMs(wie.alleSekunden, live),
    placeholderData: keepPreviousData,
  });
}

/** Löst etwas aus und liest danach alles neu, weil sich der Stand geändert hat. */
export function useAusloesen<T, A = void>(auftrag: (angabe: A) => Anfrage<T>) {
  const zwischenspeicher = useQueryClient();
  return useMutation({
    mutationFn: (angabe: A) => schicke(auftrag(angabe)),
    onSuccess: () => zwischenspeicher.invalidateQueries(),
  });
}

export function useIch() {
  return useAbfrage(lesen("/api/ich"));
}

/** Ob die angemeldete Person eine Rolle hat, und der Satz, der sonst am Knopf steht. */
export function useRolle(rolle: "pruefen" | "fachverantwortung" | "verwaltung") {
  const ich = useIch();
  const darf = ich.data?.rollen.includes(rolle) ?? false;
  return { darf, grund: darf ? undefined : `Dafür braucht es die Rolle «${rolle}»` };
}
