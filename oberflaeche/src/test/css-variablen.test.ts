import { undeclaredCssVariables } from "@eifi1/ui-kit/testing";
import { expect, it } from "vitest";

// Eine var(--x), die nirgends erklärt ist, malt nichts und meldet keinen Fehler
const quellen = import.meta.glob<string>(
  ["/src/**/*.{ts,tsx,css}", "!/src/**/*.test.{ts,tsx}", "!/src/test/**", "!/src/api/schema.d.ts"],
  { query: "?raw", import: "default", eager: true },
);

it("liest keine CSS-Variable, die nichts erklärt", () => {
  expect(undeclaredCssVariables(quellen)).toEqual([]);
});
