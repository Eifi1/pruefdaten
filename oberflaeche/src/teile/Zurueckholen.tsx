import { useConfirm } from "@eifi1/ui-kit";

import { useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage } from "../api/wege";
import { Knopf } from "./Knopf";

/** Holt eine Datei zurück, die im Speicher nur einen Löschvermerk hat. Rolle «verwaltung». */
export function Zurueckholen({ d }: { d: Schemas["Dateidetail"] }) {
  const rolle = useRolle("verwaltung");
  const bestaetige = useConfirm();
  const holen = useAusloesen((id: number) =>
    anfrage("post", "/api/dateien/{datei_id}/zurueckholen", { pfad: { datei_id: id } }),
  );
  if (!d.zurueckholbar) return null;
  return (
    <Knopf
      variant="secondary"
      size="sm"
      pending={holen.isPending}
      disabled={!rolle.darf}
      disabledReason={rolle.grund}
      fehler={holen.error?.message}
      onClick={async () => {
        const ja = await bestaetige({
          title: `${d.name} zurückholen?`,
          body: "Im Speicher liegt nur ein Löschvermerk über den Fassungen. Er wird entfernt, die Datei gilt wieder, und die Buchführung nimmt ihren Löschvermerk zurück.",
          confirmLabel: "Zurückholen",
          tone: "warning",
        });
        if (ja) holen.mutate(d.id);
      }}
    >
      Zurückholen
    </Knopf>
  );
}
