// Die Vorschau einer Messdatei und ihre Aufbereitung für das Diagramm.
/** Die Vorschau einer Messdatei, wie die Auswertung sie im Speicher abgelegt hat. */
export interface Vorschau {
  abtastrate_hz: number;
  abschnitt_s: number;
  kanaele: Record<string, { einheit: string; minimum: number[]; maximum: number[] }>;
}

export interface Zeile {
  t: number;
  [reihe: string]: number;
}

/** Legt die Hüllkurven nebeneinander: je Abschnitt eine Zeile mit Minimum und Maximum je Datei. */
export function zeilen(kanal: string, vorschauen: (Vorschau | undefined)[]): Zeile[] {
  const erste = vorschauen[0]?.kanaele[kanal];
  if (!vorschauen[0] || !erste) return [];
  return erste.minimum.map((_, i) => {
    const zeile: Zeile = { t: i * vorschauen[0]!.abschnitt_s };
    vorschauen.forEach((vorschau, nummer) => {
      const werte = vorschau?.kanaele[kanal];
      if (werte && i < werte.minimum.length) {
        zeile[`min${nummer}`] = werte.minimum[i];
        zeile[`max${nummer}`] = werte.maximum[i];
      }
    });
    return zeile;
  });
}
