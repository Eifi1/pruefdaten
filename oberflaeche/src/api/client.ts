// Jede Anfrage an die Schnittstelle geht durch diese Datei. Sie hängt den Zugang der
// angemeldeten Person an, erneuert ihn, wenn er abgelaufen ist, und macht aus einer
// Fehlantwort einen Fehler mit Meldung. Woher der Zugang kommt, weiss nur anmeldung.ts.
import type { components } from "./schema";

export type Schemas = components["schemas"];

const ABGEMELDET = "pruefdaten-abgemeldet";

/** Nur im Speicher der Seite. Nach dem Neuladen holt anmeldung.ts ihn wieder. */
let aktuell: string | null = null;

/** Was beim Erneuern herauskam. Bei «gescheitert» gilt die Anmeldung vielleicht noch. */
export type Erneuert = "neu" | "abgelaufen" | "gescheitert";
let erneuere: (() => Promise<Erneuert>) | null = null;

export function merkeZugang(wert: string | null): void {
  aktuell = wert;
}

/** Ob gerade jemand angemeldet ist, soweit die Oberfläche weiss. */
export function hatZugang(): boolean {
  return aktuell !== null;
}

export function setzeErneuern(wie: (() => Promise<Erneuert>) | null): void {
  erneuere = wie;
}

/** Der Zugang gilt nicht mehr: Die Oberfläche zeigt wieder die Anmeldung. */
export function verwirfZugang(): void {
  aktuell = null;
  window.dispatchEvent(new Event(ABGEMELDET));
}

/** Ruft `beiAbmeldung`, sobald der Zugang verworfen wurde. Gibt das Abbestellen zurück. */
export function beobachteAbmeldung(beiAbmeldung: () => void): () => void {
  window.addEventListener(ABGEMELDET, beiAbmeldung);
  return () => window.removeEventListener(ABGEMELDET, beiAbmeldung);
}

export class Fehlantwort extends Error {
  readonly status: number;

  constructor(status: number, meldung: string) {
    super(meldung);
    this.status = status;
  }
}

type Einzelwert = string | number | boolean | null | undefined;
/** Eine Liste wird zu wiederholten Parametern: status=a&status=b. */
export type Angaben = Record<string, Einzelwert | readonly Einzelwert[]>;

export function adresse(weg: string, angaben: Angaben = {}): string {
  const suche = new URLSearchParams();
  for (const [name, werte] of Object.entries(angaben)) {
    for (const wert of Array.isArray(werte) ? werte : [werte]) {
      if (wert !== null && wert !== undefined && wert !== "") suche.append(name, String(wert));
    }
  }
  const text = suche.toString();
  return text ? `${weg}?${text}` : weg;
}

/**
 * fetch mit dem Zugang der Person. Lehnt die Schnittstelle ihn ab, wird er einmal erneuert,
 * etwa nachdem der Rechner geschlafen hat. Geht das nicht, ist man abgemeldet.
 */
export async function mitZugang(weg: string, wie: RequestInit = {}): Promise<Response> {
  const einmal = (zugang: string | null) => {
    const kopf = new Headers(wie.headers);
    if (zugang) kopf.set("Authorization", `Bearer ${zugang}`);
    return fetch(weg, { ...wie, headers: kopf });
  };
  const benutzt = aktuell;
  const antwort = await einmal(benutzt);
  if (antwort.status !== 401) return antwort;
  // Inzwischen kann eine andere Anfrage ihn schon erneuert haben
  const stand = aktuell !== benutzt && aktuell !== null ? "neu" : erneuere ? await erneuere() : "abgelaufen";
  if (stand === "neu") {
    const zweite = await einmal(aktuell);
    if (zweite.status === 401) verwirfZugang();
    return zweite;
  }
  if (stand === "abgelaufen") verwirfZugang();
  return antwort;
}

async function frage(weg: string, wie: RequestInit): Promise<Response> {
  const antwort = await mitZugang(weg, wie);
  if (!antwort.ok) {
    let meldung = `Die Schnittstelle antwortet mit ${antwort.status}`;
    try {
      const inhalt: unknown = await antwort.json();
      if (inhalt && typeof inhalt === "object" && "detail" in inhalt && typeof inhalt.detail === "string") {
        meldung = inhalt.detail;
      }
    } catch {
      // keine lesbare Antwort: Es bleibt bei der Meldung mit dem Status
    }
    throw new Fehlantwort(antwort.status, meldung);
  }
  return antwort;
}

export async function hole<T>(weg: string, angaben?: Angaben): Promise<T> {
  return (await (await frage(adresse(weg, angaben), {})).json()) as T;
}

export async function sende<T>(weg: string, inhalt?: unknown, art: "POST" | "PATCH" | "PUT" | "DELETE" = "POST"): Promise<T> {
  const antwort = await frage(weg, {
    method: art,
    headers: { "Content-Type": "application/json" },
    body: inhalt === undefined ? undefined : JSON.stringify(inhalt),
  });
  return (await antwort.json()) as T;
}

/** Lädt die Originaldatei mit Anmeldung und reicht sie dem Browser zum Speichern. */
export async function ladeHerunter(weg: string, name: string): Promise<void> {
  const inhalt = await (await frage(weg, {})).blob();
  const verweis = document.createElement("a");
  verweis.href = URL.createObjectURL(inhalt);
  verweis.download = name;
  verweis.click();
  URL.revokeObjectURL(verweis.href);
}
