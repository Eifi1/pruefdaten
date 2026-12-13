import { EmptyState, SeriesChart } from "@eifi1/ui-kit";

import { useChartHex } from "../erscheinung";
import { zahl } from "../format";
import { zeilen, type Vorschau } from "./vorschau";

/**
 * Hüllkurve eines Kanals: Minimum und Maximum je Abschnitt. Zwischen beiden Linien liegt
 * jeder Messwert. Eine zweite Messdatei lässt sich darüberlegen.
 */
export function Zeitreihe({
  kanal,
  vorschauen,
  namen,
}: {
  kanal: string;
  vorschauen: (Vorschau | undefined)[];
  namen: string[];
}) {
  const farben = useChartHex();
  const daten = zeilen(kanal, vorschauen);
  const einheit = vorschauen[0]?.kanaele[kanal]?.einheit ?? "";
  if (daten.length === 0) {
    return <EmptyState variant="inline" title="Zu diesem Kanal gibt es keine Vorschau" />;
  }
  const reihen = vorschauen.flatMap((vorschau, nummer) =>
    vorschau?.kanaele[kanal]
      ? [
          { key: `max${nummer}`, label: `${namen[nummer]}: Maximum`, color: farben[nummer], dot: false, axis: "y", curve: "linear" as const, strokeWidth: 1.5 },
          { key: `min${nummer}`, label: `${namen[nummer]}: Minimum`, color: farben[nummer], dot: false, axis: "y", curve: "linear" as const, strokeWidth: 1.5, dashed: nummer > 0 },
        ]
      : [],
  );
  return (
    <SeriesChart
      aria-label={`Hüllkurve von ${kanal}`}
      rows={daten}
      series={reihen}
      x={{ type: "number", key: "t", title: "Zeit in s", format: (t) => zahl(t, 3) }}
      axes={[{ id: "y", title: einheit ? `${kanal} in ${einheit}` : kanal, format: (wert) => zahl(wert, 4) }]}
      valueFormat={(wert) => `${zahl(wert, 5)} ${einheit}`}
      height={360}
      animationMs={0}
      zoomAxes="x"
    />
  );
}
