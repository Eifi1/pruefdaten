import { EmptyState, LegendedSeriesChart, logAxis, type SeriesChartReference } from "@eifi1/ui-kit";

import { useChartHex } from "../erscheinung";
import { zahl } from "../format";
import { enden, konvergenz, type Verlauf } from "./fe";

/** Darüber stünden die Linien der Inkremente dichter als die Punkte. */
const LINIEN_HOECHSTENS = 60;

/**
 * Restkraft und Korrektur je Iteration, mit den üblichen Grenzen. Senkrechte Linien zeigen,
 * wo ein Inkrement oder ein Schritt fertig wurde und wo der Solver einen Versuch verwarf.
 */
export function Konvergenz({ verlauf }: { verlauf: Verlauf }) {
  const farben = useChartHex();
  if (verlauf.iterationen.length === 0) {
    return <EmptyState variant="inline" title="Der Solver hat noch keine Iteration gemeldet" />;
  }
  const alle = enden(verlauf);
  const gezeigt = alle.length > LINIEN_HOECHSTENS ? alle.filter((e) => e.art !== "inkrement") : alle;
  const linien: SeriesChartReference[] = gezeigt.map((e) => ({
    key: `ende-${e.inkrement.nummer}`,
    axis: "x",
    value: e.nach + 0.5,
    tone: e.art === "verworfen" ? "danger" : e.art === "schritt" ? "success" : "muted",
    dash: e.art === "schritt" ? 0 : 1,
    label: e.art === "schritt" ? `Schritt ${e.inkrement.schritt}` : undefined,
  }));
  const prozent = (wert: number) => `${zahl(10 ** wert, 3)} %`;
  return (
    <LegendedSeriesChart
      aria-label="Konvergenz je Iteration"
      rows={konvergenz(verlauf)}
      series={[
        { key: "restkraft", label: "Grösste Restkraft", color: farben[0], axis: "y", curve: "linear", dot: true },
        { key: "korrektur", label: "Grösste Korrektur der Verschiebung", color: farben[1], axis: "y", curve: "linear", dot: true },
      ]}
      x={{ type: "number", key: "x", title: "Iteration, über die ganze Rechnung", integerTicks: true, label: (n) => `Iteration ${n}` }}
      axes={[logAxis({ id: "y", title: "Abweichung in %", locale: "de-CH" })]}
      references={[
        { key: "grenze-kraft", value: Math.log10(verlauf.grenze_restkraft_prozent), color: farben[0] },
        { key: "grenze-korrektur", value: Math.log10(verlauf.grenze_korrektur_prozent), color: farben[1] },
        ...linien,
      ]}
      valueFormat={prozent}
      height={360}
      animationMs={0}
      zoomAxes="x"
    />
  );
}
