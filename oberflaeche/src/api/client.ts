// Jede Anfrage an die Schnittstelle geht durch diese Datei. Sie hängt das Kennwort der
// angemeldeten Person an und macht aus einer Fehlantwort einen Fehler mit Meldung.
import type { components } from "./schema";

export type Schemas = components["schemas"];

const ABLAGE = "pruefdaten-kennwort";
const ABGEMELDET = "pruefdaten-abgemeldet";

export function kennwort(): string | null {
  return sessionStorage.getItem(ABLAGE);
}

export function merkeKennwort(wert: string): void {
  sessionStorage.setItem(ABLAGE, wert);
}

export function meldeAb(): void {
  sessionStorage.removeItem(ABLAGE);
  window.dispatchEvent(new Event(ABGEMELDET));
}

/** Ruft `beiAbmeldung`, sobald das Kennwort verworfen wurde. Gibt das Abbestellen zurück. */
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

async function frage(weg: string, wie: RequestInit, mit?: string): Promise<Response> {
  const zugang = mit ?? kennwort();
  const antwort = await fetch(weg, {
    ...wie,
    headers: { ...wie.headers, ...(zugang ? { Authorization: `Bearer ${zugang}` } : {}) },
  });
  if (antwort.status === 401 && mit === undefined) meldeAb();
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

export async function hole<T>(weg: string, angaben?: Angaben, mit?: string): Promise<T> {
  return (await (await frage(adresse(weg, angaben), {}, mit)).json()) as T;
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
