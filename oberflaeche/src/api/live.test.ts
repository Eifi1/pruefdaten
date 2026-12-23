import { expect, it, vi } from "vitest";

import { fehlantwort, schnittstelle } from "../test/hilfen";
import { merkeZugang, setzeErneuern } from "./client";
import {
  abstandMs,
  buendler,
  NETZ_SEKUNDEN,
  SPEICHER_BUENDELN_MS,
  stromMitZugang,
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
  const b = buendler((nurSpeicher) => gelesen.push(nurSpeicher ? "speicher" : "alles"));

  for (let i = 0; i < 10; i++) {
    b.melde(true); // zehn Lebenszeichen in vier Sekunden
    vi.advanceTimersByTime(400);
  }
  expect(gelesen).toEqual([]);
  vi.advanceTimersByTime(SPEICHER_BUENDELN_MS);
  expect(gelesen).toEqual(["speicher"]);

  b.melde(true);
  b.melde(false); // eine Änderung der Buchführung nimmt das ausstehende Lebenszeichen mit
  vi.advanceTimersByTime(SPEICHER_BUENDELN_MS);
  expect(gelesen).toEqual(["speicher", "alles"]);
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
