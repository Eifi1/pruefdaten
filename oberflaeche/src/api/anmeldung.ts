// Woher der Zugang kommt. Die Schnittstelle sagt, wie man sich anmeldet:
//
//   oidc   Weiterleitung zum Anmeldedienst (Authorization Code Flow mit PKCE). Danach erneuert
//          die Oberfläche den Zugang im Hintergrund, bevor er abläuft.
//   lokal  eine der erfundenen Personen der lokalen Entwicklung, ohne Anmeldung.
import type { UserManager } from "oidc-client-ts";

import { type Erneuert, merkeZugang, type Schemas, schicke, setzeErneuern, verwirfZugang } from "./client";
import { lesen } from "./wege";

export type Wie = Schemas["Anmeldung"];
export type LokalePerson = Schemas["LokalePerson"];

/** Hierhin schickt der Anmeldedienst zurück. Dieselbe Adresse steht dort in der Einrichtung. */
export const RUECKWEG = "/anmeldung";
const PERSON = "pruefdaten-person";

export interface Beginn {
  wie: Wie;
  angemeldet: boolean;
  /** Wo man vor der Anmeldung war */
  zurueck?: string;
  fehler?: string;
}

let verwaltung: UserManager | null = null;

// --- Anmeldedienst -----------------------------------------------------------------------

/** Nur Wege dieser Anwendung, nie eine fremde Adresse. */
export function eigenerWeg(wert: unknown): string {
  return typeof wert === "string" && /^\/(?![/\\])/.test(wert) && !wert.startsWith(RUECKWEG) ? wert : "/";
}

let laeuft: Promise<Erneuert> | null = null;

/** Holt einen neuen Zugang. Nie zweimal zugleich: Der Dienst nimmt jede Erneuerung nur einmal an. */
function erneuere(m: UserManager): Promise<Erneuert> {
  laeuft ??= m
    .signinSilent()
    .then((u): Erneuert => {
      if (!u) return "abgelaufen";
      merkeZugang(u.access_token);
      return "neu";
    })
    .catch(async (grund: unknown): Promise<Erneuert> => {
      // Ohne Netz gilt die Anmeldung noch. Sagt der Dienst nein, ist sie vorbei
      if (!(grund instanceof Error) || grund.name !== "ErrorResponse") return "gescheitert";
      await m.removeUser();
      return "abgelaufen";
    })
    .finally(() => {
      laeuft = null;
    });
  return laeuft;
}

async function richteEin(wie: Wie): Promise<UserManager> {
  // Erst hier geladen: In der lokalen Entwicklung braucht es die Bibliothek nicht
  const { UserManager, WebStorageStateStore } = await import("oidc-client-ts");
  const m = new UserManager({
    authority: wie.aussteller ?? "",
    client_id: wie.client ?? "",
    scope: wie.umfang ?? "openid",
    response_type: "code",
    redirect_uri: window.location.origin + RUECKWEG,
    post_logout_redirect_uri: `${window.location.origin}/`,
    // Je Fenster und nur, bis es zugeht
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
    // Das macht erneuere(), damit es nur einen Weg dafür gibt
    automaticSilentRenew: false,
  });
  m.events.addAccessTokenExpiring(() => void erneuere(m));
  setzeErneuern(() => erneuere(m));
  verwaltung = m;
  return m;
}

async function beginneMitDienst(wie: Wie): Promise<Beginn> {
  const m = await richteEin(wie);
  const suche = new URLSearchParams(window.location.search);
  if (window.location.pathname === RUECKWEG) {
    if (!suche.has("state")) return { wie, angemeldet: false, zurueck: "/" };
    try {
      const u = await m.signinRedirectCallback();
      merkeZugang(u.access_token);
      return { wie, angemeldet: true, zurueck: eigenerWeg(u.state) };
    } catch (grund) {
      const warum = grund instanceof Error ? grund.message : "unbekannter Grund";
      return { wie, angemeldet: false, zurueck: "/", fehler: `Die Anmeldung hat nicht geklappt: ${warum}` };
    }
  }
  const u = await m.getUser();
  if (u && !u.expired) {
    merkeZugang(u.access_token);
    return { wie, angemeldet: true };
  }
  return { wie, angemeldet: Boolean(u?.refresh_token) && (await erneuere(m)) === "neu" };
}

/** Leitet zum Anmeldedienst weiter. Danach geht es dort weiter, wo man war. */
export async function meldeAnMitDienst(): Promise<void> {
  await verwaltung?.signinRedirect({ state: window.location.pathname + window.location.search });
}

// --- Lokale Entwicklung ------------------------------------------------------------------

/** Was eine Person mehr darf als lesen. Lesen darf jede. */
export function rolleVon(p: LokalePerson): string {
  return p.rollen.filter((r) => r !== "lesen").join(", ") || "nur lesen";
}

export function werde(p: LokalePerson): void {
  merkeZugang(p.zugang);
  // Je Fenster eine eigene Person, ein neues Fenster beginnt mit der letzten
  sessionStorage.setItem(PERSON, p.name);
  localStorage.setItem(PERSON, p.name);
}

function startPerson(personen: LokalePerson[]): LokalePerson | undefined {
  const zuletzt = sessionStorage.getItem(PERSON) ?? localStorage.getItem(PERSON);
  return (
    personen.find((p) => p.name === zuletzt) ?? personen.find((p) => p.rollen.includes("pruefen")) ?? personen[0]
  );
}

// --- Beides ------------------------------------------------------------------------------

let beginnt: Promise<Beginn> | null = null;

/** Fragt, wie man sich anmeldet, und ob man es schon ist. */
export function beginne(): Promise<Beginn> {
  beginnt ??= schicke(lesen("/api/anmeldung"))
    .then((wie): Promise<Beginn> | Beginn => {
      if (wie.art === "oidc") return beginneMitDienst(wie);
      const person = startPerson(wie.personen);
      if (person) werde(person);
      return { wie, angemeldet: person !== undefined };
    })
    .finally(() => {
      beginnt = null;
    });
  return beginnt;
}

/** Meldet auch beim Anmeldedienst ab: Sonst wäre man mit einem Klick wieder drin. */
export async function meldeAb(): Promise<void> {
  if (verwaltung) {
    try {
      await verwaltung.signoutRedirect();
      return;
    } catch {
      await verwaltung.removeUser(); // Der Dienst antwortet nicht: wenigstens hier abmelden
    }
  }
  verwirfZugang();
}
