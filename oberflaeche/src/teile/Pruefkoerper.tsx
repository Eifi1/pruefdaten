import { EmptyState, lerpHex, ToggleGroup } from "@eifi1/ui-kit";
import { useState } from "react";

import { useHeatStops } from "../erscheinung";
import { ganz, zahl } from "../format";
import { type Feld, flaechen, ueberhoehung, type Verlauf } from "./fe";

const RAND = 2;

/**
 * Der Stab von der Seite, verformt und nach Vergleichsspannung gefärbt. Das untere,
 * eingespannte Ende liegt links. Die gestrichelte Linie ist die Form vor der Rechnung.
 */
export function Pruefkoerper({ verlauf }: { verlauf: Verlauf }) {
  const farben = useHeatStops();
  const [gewaehlt, setGewaehlt] = useState<number | null>(null);
  const { felder } = verlauf;
  const feld = felder.find((f) => f.schritt === gewaehlt) ?? felder.at(-1);
  if (!feld) {
    return <EmptyState variant="inline" title="Noch ist kein Inkrement konvergiert" />;
  }
  const faktor = ueberhoehung(feld.punkte);
  const verformt = flaechen(feld, faktor);
  const spannungen = verformt.map((f) => f.spannung);
  const [kleinste, groesste] = [Math.min(...spannungen), Math.max(...spannungen)];
  const farbe = (wert: number) =>
    lerpHex(farben.neutral, farben.seqHigh, groesste > kleinste ? (wert - kleinste) / (groesste - kleinste) : 1);

  const vorher = umriss(feld);
  const alle = [...vorher, ...verformt.flatMap((f) => f.ecken)];
  const [z, x] = [alle.map((p) => p[0]), alle.map((p) => p[1])];
  const [links, oben] = [Math.min(...z) - RAND, Math.min(...x) - RAND];
  const [breite, hoehe] = [Math.max(...z) + RAND - links, Math.max(...x) + RAND - oben];
  const knoten = verlauf.groesste_restkraft;

  return (
    <div className="flex flex-col gap-3">
      {felder.length > 1 ? (
        <div className="w-64">
          <ToggleGroup<string>
            aria-label="Schritt"
            size="sm"
            value={String(feld.schritt)}
            onChange={(schritt) => setGewaehlt(Number(schritt))}
            options={felder.map((f) => ({ value: String(f.schritt), label: `Schritt ${f.schritt}` }))}
          />
        </div>
      ) : null}
      <svg
        role="img"
        aria-label={`Prüfkörper nach Schritt ${feld.schritt}, Verformung ${ganz(faktor)}-fach`}
        viewBox={`${links} ${oben} ${breite} ${hoehe}`}
        className="max-h-80 w-full text-default"
      >
        {verformt.map((f, i) => (
          <polygon key={i} points={f.ecken.map((p) => p.join(",")).join(" ")} fill={farbe(f.spannung)} stroke="currentColor" strokeWidth={0.05}>
            <title>{ganz(Math.round(f.spannung))} MPa</title>
          </polygon>
        ))}
        <polygon points={vorher.map((p) => p.join(",")).join(" ")} fill="none" stroke="currentColor" strokeWidth={0.1} strokeDasharray="0.8 0.6" />
        {knoten ? (
          <circle cx={knoten.z} cy={knoten.x} r={0.8} fill="none" stroke="currentColor" strokeWidth={0.2}>
            <title>Knoten {knoten.nummer}: grösste Restkraft</title>
          </circle>
        ) : null}
      </svg>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted">
        <span className="flex items-center gap-2">
          {ganz(Math.round(kleinste))} MPa
          <span
            aria-hidden
            className="h-3 w-32 rounded-sm"
            style={{ background: `linear-gradient(to right, ${farben.neutral}, ${farben.seqHigh})` }}
          />
          {ganz(Math.round(groesste))} MPa
        </span>
        <span>
          Verformung {ganz(faktor)}-fach, Modellzeit {zahl(feld.modellzeit)}
        </span>
      </div>
    </div>
  );
}

/** Der Rand der unverformten Seite, einmal herum. */
function umriss({ punkte, je_reihe: n }: Feld): [number, number][] {
  const eine = punkte.filter((_, i) => i % n === 0);
  const andere = punkte.filter((_, i) => i % n === n - 1).reverse();
  return [...eine, ...andere].map((p) => [p.z, p.x]);
}
