// Stellt eine Seite so auf, wie die Anwendung es tut, und beantwortet ihre Anfragen aus
// einer Tabelle statt von der Schnittstelle.
import { ConfirmProvider, UiKitProvider } from "@eifi1/ui-kit";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

export interface Anfrage {
  art: string;
  weg: string;
  kennwort: string | null;
  inhalt: unknown;
}

type Antwort = unknown | ((anfrage: Anfrage) => unknown);

/** Eine Fehlantwort der Schnittstelle, wie FastAPI sie schreibt. */
export function fehlantwort(status: number, detail: string) {
  return { __status: status, detail };
}

/**
 * Ersetzt fetch. `antworten` ordnet «GET /api/weg» eine Antwort zu. Der längste passende
 * Anfang gewinnt, damit «/api/dateien/7» nicht bei «/api/dateien» landet.
 */
export function schnittstelle(antworten: Record<string, Antwort>): Anfrage[] {
  const gesehen: Anfrage[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (ziel: string, wie: RequestInit = {}) => {
      const kopf = new Headers(wie.headers);
      const anfrage: Anfrage = {
        art: wie.method ?? "GET",
        weg: ziel,
        kennwort: kopf.get("Authorization")?.replace("Bearer ", "") ?? null,
        inhalt: typeof wie.body === "string" ? JSON.parse(wie.body) : undefined,
      };
      gesehen.push(anfrage);
      const schluessel = Object.keys(antworten)
        .filter((k) => `${anfrage.art} ${anfrage.weg}`.startsWith(k))
        .sort((a, b) => b.length - a.length)[0];
      if (schluessel === undefined) {
        return new Response(JSON.stringify({ detail: `Im Test nicht vorgesehen: ${anfrage.art} ${ziel}` }), { status: 404 });
      }
      const antwort = antworten[schluessel];
      const inhalt = (typeof antwort === "function" ? antwort(anfrage) : antwort) as { __status?: number };
      return new Response(JSON.stringify(inhalt), { status: inhalt?.__status ?? 200 });
    }),
  );
  return gesehen;
}

export function stelleAuf(seite: ReactElement, weg = "/") {
  const zwischenspeicher = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <UiKitProvider locale="de-CH">
      <QueryClientProvider client={zwischenspeicher}>
        <MemoryRouter initialEntries={[weg]}>
          <ConfirmProvider>{seite}</ConfirmProvider>
        </MemoryRouter>
      </QueryClientProvider>
    </UiKitProvider>,
  );
}

export const LEA = { name: "Lea Lesen", rollen: ["lesen"] };
export const PAUL = { name: "Paul Prüfer", rollen: ["lesen", "pruefen"] };
export const FRIEDA = { name: "Frieda Fachverantwortung", rollen: ["fachverantwortung", "lesen"] };

/**
 * Ob ein Knopf gesperrt ist. Das ui-kit sperrt einen Knopf mit Begründung über
 * aria-disabled, damit er den Fokus behält und die Begründung vorgelesen wird.
 */
export function gesperrt(knopf: HTMLElement): boolean {
  return knopf.getAttribute("aria-disabled") === "true" || (knopf as HTMLButtonElement).disabled;
}
