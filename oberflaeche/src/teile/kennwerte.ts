// Kennwerte einer Rechnung als flache Liste, damit sich zwei Rechnungen vergleichen lassen.
import type { Schemas } from "../api/client";

export type Kennwerte = Schemas["KennwerteAus"];

export interface Wert {
  schluessel: string;
  gruppe: string;
  bezeichnung: string;
  wert: number | null;
  einheit: string;
}

export function flach(k: Kennwerte): Wert[] {
  const werte: Wert[] = [];
  const dazu = (gruppe: string, bezeichnung: string, wert: number | null | undefined, einheit: string) =>
    werte.push({ schluessel: `${gruppe}.${bezeichnung}`, gruppe, bezeichnung, wert: wert ?? null, einheit });
  dazu("Messdatei", "Dauer", k.datei.dauer_s, "s");
  dazu("Messdatei", "Abtastrate", k.datei.abtastrate_hz, "Hz");
  dazu("Messdatei", "Anzahl Schwingspiele", k.datei.anzahl_schwingspiele, "");
  dazu("Messdatei", "Steifigkeit", k.datei.steifigkeit_n_je_mm, "N/mm");
  dazu("Messdatei", "Arbeit", k.datei.arbeit_j, "J");
  for (const kanal of k.kanaele) {
    dazu(kanal.signal, "Minimum", kanal.minimum, kanal.einheit);
    dazu(kanal.signal, "Maximum", kanal.maximum, kanal.einheit);
    dazu(kanal.signal, "Mittelwert", kanal.mittelwert, kanal.einheit);
    for (const [name, zusatz] of Object.entries(kanal.zusatz)) dazu(kanal.signal, name, zusatz.wert, zusatz.einheit);
  }
  for (const r of k.regelguete) {
    const gruppe = `Regelgüte ${r.regelkreis}`;
    dazu(gruppe, "Mittlere Abweichung", r.mae, r.einheit);
    dazu(gruppe, "RMSE", r.rmse, r.einheit);
    dazu(gruppe, "Grösste Abweichung", r.groesste_abweichung, r.einheit);
    dazu(gruppe, "R²", r.r2, "");
  }
  return werte;
}

export interface Unterschied extends Wert {
  anderer: number | null;
  /** anderer minus wert, leer, wenn einer der beiden fehlt */
  differenz: number | null;
}

/** Stellt zwei Rechnungen nebeneinander. Was nur in einer vorkommt, bleibt in der anderen leer. */
export function vergleiche(a: Kennwerte, b: Kennwerte): Unterschied[] {
  const andere = new Map(flach(b).map((w) => [w.schluessel, w]));
  const zeilen: Unterschied[] = flach(a).map((w) => {
    const anderer = andere.get(w.schluessel)?.wert ?? null;
    andere.delete(w.schluessel);
    return { ...w, anderer, differenz: w.wert !== null && anderer !== null ? anderer - w.wert : null };
  });
  for (const w of andere.values()) zeilen.push({ ...w, wert: null, anderer: w.wert, differenz: null });
  return zeilen;
}

/** Eine Rechnung in Worten, etwa «Fassung 2, Version 1.0.0». */
export function rechnung(fassung: number, version: string): string {
  return `Fassung ${fassung}, Version ${version}`;
}
