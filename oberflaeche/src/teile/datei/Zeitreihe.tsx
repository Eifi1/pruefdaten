// Reiter «Zeitreihe»: die Hüllkurve eines Kanals, auf Wunsch mit einem zweiten Lastzyklus.
import {
  Select,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage } from "../../api/abfragen";
import type { Schemas } from "../../api/client";
import { lesen } from "../../api/wege";
import { zahl } from "../../format";
import { Geladen } from "../Geladen";
import { Zeitreihe } from "../Zeitreihe";

type Detail = Schemas["Dateidetail"];

export function ReiterZeitreihe({ d }: { d: Detail }) {
  const [kanal, setKanal] = useState("kraft_ist");
  const [dazu, setDazu] = useState("");
  const eigene = useAbfrage(lesen("/api/dateien/{datei_id}/vorschau", { pfad: { datei_id: d.id } }));
  const nachbarn = useAbfrage(
    d.versuch_id
      ? lesen("/api/dateien", { suche: { versuch_id: d.versuch_id, status: ["geprueft"], je_seite: 200 } })
      : null,
  );
  const andere = useAbfrage(
    dazu ? lesen("/api/dateien/{datei_id}/vorschau", { pfad: { datei_id: Number(dazu) } }) : null,
  );
  const andererName = nachbarn.data?.zeilen.find((z) => String(z.id) === dazu);

  return (
    <Geladen abfrage={eigene}>
      {(vorschau) => (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:max-w-2xl">
            <Select label="Kanal" value={kanal} onChange={(e) => setKanal(e.target.value)}>
              {Object.entries(vorschau.kanaele).map(([signal, werte]) => (
                <option key={signal} value={signal}>
                  {signal} in {werte.einheit}
                </option>
              ))}
            </Select>
            <Select label="Darüberlegen" value={dazu} onChange={(e) => setDazu(e.target.value)}>
              <option value="">keinen anderen Lastzyklus</option>
              {(nachbarn.data?.zeilen ?? [])
                .filter((z) => z.id !== d.id)
                .sort((a, b) => (a.lastzyklus ?? 0) - (b.lastzyklus ?? 0))
                .map((z) => (
                  <option key={z.id} value={z.id}>
                    Lastzyklus {z.lastzyklus}
                  </option>
                ))}
            </Select>
          </div>
          <Zeitreihe
            kanal={kanal}
            vorschauen={dazu ? [vorschau, andere.data] : [vorschau]}
            namen={[`Lastzyklus ${d.lastzyklus ?? "?"}`, `Lastzyklus ${andererName?.lastzyklus ?? "?"}`]}
          />
          <p className="text-sm text-muted">
            Hüllkurve aus Minimum und Maximum je Abschnitt von {zahl(vorschau.abschnitt_s * 1000, 3)} ms.
            Jeder Messwert liegt zwischen den beiden Linien, Spitzen gehen nicht verloren. Für einzelne
            Messwerte gibt es die Originaldatei.
          </p>
        </div>
      )}
    </Geladen>
  );
}
