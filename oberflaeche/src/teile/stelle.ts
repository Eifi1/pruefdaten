// Verweise auf die Stelle im Quelltext, an der ein Kennwert gerechnet wird. Die Schlüssel
// legt die Fachlogik fest (pruefdaten_fachlogik.herkunft).

/** Der Weg zur Stelle, an der ein Kennwert gerechnet wird. */
export function zurStelle(version: string, kennwert: string): string {
  return `/rechenvorschriften/${encodeURIComponent(version)}?kennwert=${encodeURIComponent(kennwert)}`;
}

/** Was auf der Seite einer Datei zu sehen ist, und wo es gerechnet wird. */
export const KENNWERTE_IM_QUELLTEXT = [
  ["grundkennwerte", "Minimum, Maximum, Mittelwert"],
  ["schwingspiele", "Schwingspiele"],
  ["kollektiv", "Kollektiv"],
  ["regelguete", "Regelgüte"],
  ["steifigkeit", "Steifigkeit"],
  ["arbeit", "Arbeit"],
  ["hauptfrequenz", "Hauptfrequenz"],
  ["auswertung", "alles in einem Aufruf"],
] as const;
