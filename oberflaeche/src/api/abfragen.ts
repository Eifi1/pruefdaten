// Die Abfragen der Seiten. Der Weg ist zugleich der Schlüssel im Zwischenspeicher.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { hole, sende, type Schemas } from "./client";

type Angaben = Record<string, string | number | boolean | null | undefined>;

/** Liest einen Weg der Schnittstelle. `alleSekunden` fragt regelmässig neu. */
export function useAbfrage<T>(
  weg: string | null,
  angaben?: Angaben,
  wie: { alleSekunden?: number } = {},
) {
  return useQuery({
    queryKey: [weg, angaben ?? {}],
    queryFn: () => hole<T>(weg as string, angaben),
    enabled: weg !== null,
    refetchInterval: wie.alleSekunden ? wie.alleSekunden * 1000 : false,
    placeholderData: (vorher) => vorher,
  });
}

/** Löst etwas aus und liest danach alles neu, weil sich der Stand geändert hat. */
export function useAusloesen<T, A = void>(weg: (angabe: A) => string, inhalt?: (angabe: A) => unknown) {
  const zwischenspeicher = useQueryClient();
  return useMutation({
    mutationFn: (angabe: A) => sende<T>(weg(angabe), inhalt ? inhalt(angabe) : undefined),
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
