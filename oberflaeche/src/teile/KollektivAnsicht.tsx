// Das Kollektiv einer Messdatei oder eines Dauerlaufs, mit der Wahl des Signals. Angeboten
// wird, was gemessen ist und wofür die Fachlogik Klassen kennt: Kraft, Drehmoment, Druck.
import { Select } from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { Geladen } from "./Geladen";
import { mitKollektiv } from "./kollektiv";
import { KollektivMatrix } from "./KollektivMatrix";

export function KollektivAnsicht({ quelle, gemessen }: { quelle: string; gemessen: string[] }) {
  const [gewaehlt, setGewaehlt] = useState("kraft_ist");
  const regeln = useAbfrage<Schemas["Regeln"]>("/api/regeln");
  const wahl = regeln.data ? mitKollektiv(regeln.data, gemessen) : [];
  const signal = wahl.some((w) => w.signal === gewaehlt) ? gewaehlt : (wahl[0]?.signal ?? gewaehlt);
  const kollektiv = useAbfrage<Schemas["KollektivAus"]>(regeln.isPending ? null : `${quelle}/kollektiv`, { signal });
  return (
    <div className="flex flex-col gap-4">
      {wahl.length > 0 ? (
        <div className="max-w-xs">
          <Select label="Signal" value={signal} onChange={(e) => setGewaehlt(e.target.value)}>
            {wahl.map((w) => (
              <option key={w.signal} value={w.signal}>
                {w.name}
              </option>
            ))}
          </Select>
        </div>
      ) : null}
      <Geladen abfrage={kollektiv}>{(daten) => <KollektivMatrix kollektiv={daten} />}</Geladen>
    </div>
  );
}
