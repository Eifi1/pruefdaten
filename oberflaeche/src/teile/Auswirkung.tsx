// Durchspielen, was eine geänderte Rechnung auslösen würde. Liest nur.
import { Select } from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { ganz } from "../format";
import { Geladen } from "./Geladen";
import { Verweis } from "./Verweis";

type Folge = Schemas["Auswirkung"];

function Folgen({ f, geprueft }: { f: Folge; geprueft?: number }) {
  const signale = f.braucht.length > 0 ? `Betroffen ist jede Datei mit ${f.braucht.join(" und ")}.` : "Betroffen ist jede Datei.";
  if (f.dateien === 0) return <p>{signale} Keine Datei im Bestand enthält das zurzeit, nachzurechnen wäre nichts.</p>;
  return (
    <div className="flex flex-col gap-2" aria-live="polite">
      <p>
        {signale} Nachzurechnen wären{" "}
        <strong>
          {ganz(f.dateien)}
          {geprueft === undefined ? "" : ` von ${ganz(geprueft)}`} Dateien
        </strong>
        .
      </p>
      <p>
        Dauerläufe:{" "}
        {f.versuche.map((v, i) => (
          <span key={v.id}>
            {i > 0 ? ", " : ""}
            <Verweis zu={`/versuche/${v.id}`}>{v.name}</Verweis>
          </span>
        ))}
        . Ist einer davon fertig, bekommt sein Prüfbericht einen neuen Entwurf.
      </p>
      {f.beispiel === null ? null : (
        <p className="text-sm">
          <Verweis zu={`/dateien/${f.beispiel}`}>Eine betroffene Messdatei ansehen</Verweis>
        </p>
      )}
    </div>
  );
}

export function Auswirkung({ beginn }: { beginn?: string }) {
  const folgen = useAbfrage(lesen("/api/rechenvorschriften/auswirkungen"));
  const stand = useAbfrage(lesen("/api/rechenvorschriften"));
  const [name, setName] = useState(beginn);
  return (
    <Geladen abfrage={folgen}>
      {(alle) => {
        const f = alle.find((einer) => einer.name === name) ?? alle[0];
        if (!f) return null;
        return (
          <div className="flex flex-col gap-3">
            <div className="max-w-xs">
              <Select label="Rechnung" value={f.name} onChange={(e) => setName(e.target.value)}>
                {alle.map((einer) => (
                  <option key={einer.name} value={einer.name}>
                    {einer.bezeichnung}
                  </option>
                ))}
              </Select>
            </div>
            <Folgen f={f} geprueft={stand.data?.geprueft} />
          </div>
        );
      }}
    </Geladen>
  );
}
