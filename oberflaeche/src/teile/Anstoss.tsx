import { useAusloesen, useRolle } from "../api/abfragen";
import { anfrage } from "../api/wege";
import { Knopf } from "./Knopf";

/** Lässt eine Datei noch einmal verarbeiten. Braucht die Rolle «pruefen». */
export function Anstoss({ dateiId, klein = false }: { dateiId: number; klein?: boolean }) {
  const rolle = useRolle("pruefen");
  const anstoss = useAusloesen((id: number) =>
    anfrage("post", "/api/dateien/{datei_id}/anstoss", { pfad: { datei_id: id } }),
  );
  return (
    <Knopf
      variant={klein ? "secondary" : "accent"}
      size={klein ? "sm" : "md"}
      pending={anstoss.isPending}
      disabled={!rolle.darf}
      disabledReason={rolle.grund}
      fehler={anstoss.error?.message}
      onClick={() => anstoss.mutate(dateiId)}
    >
      Erneut verarbeiten
    </Knopf>
  );
}
