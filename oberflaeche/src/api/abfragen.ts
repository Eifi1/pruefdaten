// Die Abfragen der Seiten. Der Weg ist zugleich der Schlüssel im Zwischenspeicher.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { hole, sende, type Schemas } from "./client";
import { abstandMs, useLiveZustand } from "./live";

type Angaben = Record<string, string | number | boolean | null | undefined>;

/** Liest einen Weg der Schnittstelle. `alleSekunden` fragt regelmässig neu, solange keine
 *  Live-Aktualisierung steht (siehe live.ts). */
export function useAbfrage<T>(
  weg: string | null,
  angaben?: Angaben,
  wie: { alleSekunden?: number } = {},
) {
  const live = useLiveZustand() === "live";
  return useQuery({
    queryKey: [weg, angaben ?? {}],
    queryFn: () => hole<T>(weg as string, angaben),
    enabled: weg !== null,
    refetchInterval: abstandMs(wie.alleSekunden, live),
    placeholderData: (vorher) => vorher,
  });
}

/** Löst etwas aus und liest danach alles neu, weil sich der Stand geändert hat. */
export function useAusloesen<T, A = void>(
  weg: (angabe: A) => string,
  inhalt?: (angabe: A) => unknown,
  art: "POST" | "PATCH" | "PUT" | "DELETE" | ((angabe: A) => "POST" | "PATCH" | "PUT" | "DELETE") = "POST",
) {
  const zwischenspeicher = useQueryClient();
  return useMutation({
    mutationFn: (angabe: A) =>
      sende<T>(weg(angabe), inhalt ? inhalt(angabe) : undefined, typeof art === "function" ? art(angabe) : art),
    onSuccess: () => zwischenspeicher.invalidateQueries(),
  });
}

export function useIch() {
  return useAbfrage<Schemas["Ich"]>("/api/ich");
}

/** Ob die angemeldete Person eine Rolle hat, und der Satz, der sonst am Knopf steht. */
export function useRolle(rolle: "pruefen" | "fachverantwortung" | "verwaltung") {
  const ich = useIch();
  const darf = ich.data?.rollen.includes(rolle) ?? false;
  return { darf, grund: darf ? undefined : `Dafür braucht es die Rolle «${rolle}»` };
}
