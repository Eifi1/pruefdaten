import { EmptyState, LegendedSeriesChart } from "@eifi1/ui-kit";

import { useChartHex } from "../erscheinung";
import { zahl } from "../format";
import { kraftWeg, type Verlauf } from "./fe";

/** Kraft über Weg am oberen Ende, je konvergiertem Inkrement ein Punkt. */
export function KraftWeg({ verlauf }: { verlauf: Verlauf }) {
  const farben = useChartHex();
  const punkte = kraftWeg(verlauf);
  if (punkte.length === 0) {
    return <EmptyState variant="inline" title="Noch ist kein Inkrement konvergiert" />;
  }
  return (
    <LegendedSeriesChart
      aria-label="Kraft über Weg"
      rows={punkte}
      series={[{ key: "kraft", label: "Kraft", color: farben[0], curve: "linear", dot: true }]}
      x={{ type: "number", key: "weg", title: "Weg am oberen Ende in mm", label: (weg) => `${zahl(Number(weg), 3)} mm` }}
      axes={[{ id: "y", title: "Kraft in kN" }]}
      valueFormat={(wert) => `${zahl(wert, 3)} kN`}
      height={320}
      animationMs={0}
    />
  );
}
