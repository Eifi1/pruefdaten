// Jede Anfrage an die Schnittstelle geht durch diese Datei. Sie hängt den Zugang der
// angemeldeten Person an, erneuert ihn, wenn er abgelaufen ist, und macht aus einer
// Fehlantwort einen Fehler mit Meldung. Woher der Zugang kommt, weiss nur anmeldung.ts.
import type { components } from "./schema";
import { type Anfrage, adresse } from "./wege";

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

async function frage(a: Anfrage<unknown>): Promise<Response> {
  const antwort = await mitZugang(adresse(a), {
    method: a.art.toUpperCase(),
    headers: a.art === "get" ? undefined : { "Content-Type": "application/json" },
    body: a.inhalt === undefined ? undefined : JSON.stringify(a.inhalt),
  });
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

/** Schickt eine Anfrage und liest die Antwort. */
export async function schicke<T>(a: Anfrage<T>): Promise<T> {
  return (await (await frage(a)).json()) as T;
}

/** Lädt eine Datei mit Anmeldung und reicht sie dem Browser zum Speichern. */
export async function ladeHerunter(a: Anfrage<unknown>, name: string): Promise<void> {
  const inhalt = await (await frage(a)).blob();
  const verweis = document.createElement("a");
  verweis.href = URL.createObjectURL(inhalt);
  verweis.download = name;
  verweis.click();
  URL.revokeObjectURL(verweis.href);
}
