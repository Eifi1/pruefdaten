// Reiter «Kollektiv» einer Messdatei.
import { useAbfrage } from "../../api/abfragen";
import type { Schemas } from "../../api/client";
import { lesen } from "../../api/wege";
import { Geladen } from "../Geladen";
import { KollektivAnsicht } from "../KollektivAnsicht";

type Detail = Schemas["Dateidetail"];

export function ReiterKollektiv({ d }: { d: Detail }) {
  const vorschau = useAbfrage(lesen("/api/dateien/{datei_id}/vorschau", { pfad: { datei_id: d.id } }));
  return (
    <Geladen abfrage={vorschau}>
      {(v) => (
        <KollektivAnsicht
          kollektivZu={(signal) =>
            lesen("/api/dateien/{datei_id}/kollektiv", { pfad: { datei_id: d.id }, suche: { signal } })
          }
          gemessen={Object.keys(v.kanaele)}
        />
      )}
    </Geladen>
  );
}
