import { expect, it, vi } from "vitest";

import { fehlantwort, schnittstelle } from "../test/hilfen";
import { merkeZugang, setzeErneuern } from "./client";
import {
  abstandMs,
  bereichVon,
  buendler,
  NETZ_SEKUNDEN,
  SPEICHER_BUENDELN_MS,
  stromMitZugang,
  zeigtFe,
  zeigtSpeicher,
} from "./live";

it("fragt ohne Strom so oft wie die Seite will, mit Strom nur als Netz", () => {
  expect(abstandMs(10, false)).toBe(10_000);
  expect(abstandMs(10, true)).toBe(NETZ_SEKUNDEN * 1000);
  expect(abstandMs(120, true)).toBe(120_000);
  expect(abstandMs(undefined, true)).toBe(false);
});

it("ein Lebenszeichen betrifft nur, was den Stand der Messrechner zeigt", () => {
  expect(["/api/stand", "/api/profillaeufe", "/api/dateien", "/api/dateien/7"].every(zeigtSpeicher)).toBe(true);
  expect(["/api/versuche", "/api/regeln", "/api/ich"].some(zeigtSpeicher)).toBe(false);
});

it("liest bei Lebenszeichen höchstens alle fünf Sekunden neu, bei der Buchführung sofort", () => {
  vi.useFakeTimers();
  const gelesen: string[] = [];
  const b = buendler((bereich) => gelesen.push(bereich));

  for (let i = 0; i < 10; i++) {
    b.melde("speicher"); // zehn Lebenszeichen in vier Sekunden
    vi.advanceTimersByTime(400);
  }
  expect(gelesen).toEqual([]);
  vi.advanceTimersByTime(SPEICHER_BUENDELN_MS);
  expect(gelesen).toEqual(["speicher"]);

  b.melde("speicher");
  b.melde("alles"); // eine Änderung der Buchführung nimmt das ausstehende Lebenszeichen mit
  vi.advanceTimersByTime(SPEICHER_BUENDELN_MS);
  expect(gelesen).toEqual(["speicher", "alles"]);
  vi.useRealTimers();
});

it("eine Iteration liest nur die FE-Rechnungen neu, und das gleich", () => {
  vi.useFakeTimers();
  const gelesen: string[] = [];
  const b = buendler((bereich) => gelesen.push(bereich));
  const meldung = (tabelle: string) => ({ event: "aenderung", data: JSON.stringify({ tabelle }) });

  expect(bereichVon(meldung("datei"))).toBe("alles");
  expect(bereichVon({ event: "bereit", data: "{}" })).toBe("alles");
  b.melde(bereichVon(meldung("lebenszeichen")));
  b.melde(bereichVon(meldung("fe_iteration")));
  b.melde(bereichVon(meldung("fe_inkrement")));
  vi.advanceTimersByTime(1000);
  // Ein wartendes Lebenszeichen hält sie nicht auf, und beide Meldungen geben ein Neulesen
  expect(gelesen).toEqual(["fe"]);

  expect(["/api/fe-rechnungen", "/api/fe-rechnungen/7"].every(zeigtFe)).toBe(true);
  expect(["/api/stand", "/api/dateien"].some(zeigtFe)).toBe(false);
  b.schliesse();
  vi.useRealTimers();
});

// Das Kit beendet einen Strom nach 401 für immer und versucht es nach einem Fehler wieder
it("der Strom versucht es wieder, wenn sich der Zugang nur gerade nicht erneuern liess", async () => {
  merkeZugang("alt");
  schnittstelle({ "GET /api/aenderungen": fehlantwort(401, "abgelaufen") });
  setzeErneuern(async () => "gescheitert");

  await expect(stromMitZugang("/api/aenderungen")).rejects.toThrow("nicht erneuern");
});

it("der Strom endet, wenn die Anmeldung vorbei ist", async () => {
  merkeZugang("alt");
  schnittstelle({ "GET /api/aenderungen": fehlantwort(401, "abgelaufen") });
  setzeErneuern(async () => "abgelaufen");

  expect((await stromMitZugang("/api/aenderungen")).status).toBe(401);
});
