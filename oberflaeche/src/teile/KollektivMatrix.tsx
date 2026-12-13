import { EmptyState, lerpHex, textOn, ToggleGroup, Tooltip } from "@eifi1/ui-kit";
import { useState } from "react";

import { useHeatStops } from "../erscheinung";
import { ganz, zahl } from "../format";
import { belegterAusschnitt, matrix, mitten, type Kollektiv } from "./kollektiv";

type Ansicht = "richtung" | "gefaltet";

/**
 * Das Kollektiv als Matrix: Zeile ist der Wert, von dem ein Schwingspiel ausgeht, Spalte
 * der Wert, zu dem es läuft. Die Zahl steht in der Zelle, die Farbe zeigt nur die Grösse.
 */
export function KollektivMatrix({ kollektiv }: { kollektiv: Kollektiv }) {
  const [ansicht, setAnsicht] = useState<Ansicht>("richtung");
  const farben = useHeatStops();
  const gefaltet = ansicht === "gefaltet";
  const m = matrix(kollektiv, gefaltet);
  const mitte = mitten(kollektiv);
  const klassen = belegterAusschnitt(m);

  if (kollektiv.summe === 0) {
    return <EmptyState variant="inline" title="Keine Schwingspiele in den Klassen" />;
  }
  const wert = (nummer: number) => zahl(mitte.get(nummer) ?? 0, 6);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-64">
          <ToggleGroup<Ansicht>
            aria-label="Darstellung des Kollektivs"
            size="sm"
            value={ansicht}
            onChange={setAnsicht}
            options={[
              { value: "richtung", label: "von und nach" },
              { value: "gefaltet", label: "gefaltet" },
            ]}
          />
        </div>
        <p className="text-sm text-muted">
          {ganz(kollektiv.summe)} Schwingspiele aus {ganz(kollektiv.messdateien)}{" "}
          {kollektiv.messdateien === 1 ? "Messdatei" : "Messdateien"}, Werte in {kollektiv.einheit}
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="border-separate border-spacing-0.5 text-xs tabular-nums" aria-label="Kollektiv">
          <thead>
            <tr>
              <th className="p-1 text-end font-normal text-muted">
                {gefaltet ? "unten ↓ oben →" : "von ↓ nach →"}
              </th>
              {klassen.map((nach) => (
                <th key={nach} scope="col" className="min-w-10 p-1 text-center font-medium">
                  {wert(nach)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {klassen.map((von) => (
              <tr key={von}>
                <th scope="row" className="p-1 text-end font-medium">
                  {wert(von)}
                </th>
                {klassen.map((nach) => {
                  const anzahl = m.anzahl.get(von)?.get(nach) ?? 0;
                  if (anzahl === 0) {
                    return <td key={nach} className="h-7 rounded-sm" style={{ background: farben.empty }} />;
                  }
                  // Eine Farbe von hell nach kräftig, nie unter einem Fünftel, damit auch
                  // eine einzelne Zählung sichtbar bleibt
                  const farbe = lerpHex(farben.neutral, farben.seqHigh, 0.2 + 0.8 * (anzahl / m.groesste));
                  return (
                    <td key={nach} className="h-7 rounded-sm p-0 text-center" style={{ background: farbe, color: textOn(farbe) }}>
                      <Tooltip
                        block
                        label={`${gefaltet ? "zwischen" : "von"} ${wert(von)} ${gefaltet ? "und" : "nach"} ${wert(nach)} ${kollektiv.einheit}: ${ganz(anzahl)} Schwingspiele`}
                      >
                        <span className="block px-1 py-1">{ganz(anzahl)}</span>
                      </Tooltip>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {gefaltet ? null : (
        <p className="text-sm text-muted">
          Oberhalb der Diagonale beginnt ein Schwingspiel steigend, unterhalb fallend. Bei gleich grossen
          Schwingspielen entscheidet das Rauschen über die Richtung: Wer sie nicht braucht, sieht gefaltet
          die Summe beider Hälften.
        </p>
      )}
    </div>
  );
}
