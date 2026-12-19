import { expect, it } from "vitest";

import { abstandMs, NETZ_SEKUNDEN, zeigtSpeicher } from "./live";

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
