import { expect, it } from "vitest";

import { zeilen, type Vorschau } from "./vorschau";

const eine: Vorschau = {
  format: 1,
  abtastrate_hz: 1000,
  abschnitt_s: 0.01,
  kanaele: { kraft_ist: { einheit: "N", minimum: [-10, -20, -30], maximum: [10, 20, 30] } },
};
const kuerzere: Vorschau = {
  format: 1,
  abtastrate_hz: 1000,
  abschnitt_s: 0.01,
  kanaele: { kraft_ist: { einheit: "N", minimum: [-11, -21], maximum: [11, 21] } },
};

it("legt je Abschnitt Minimum und Maximum auf die Zeitachse", () => {
  expect(zeilen("kraft_ist", [eine])).toEqual([
    { t: 0, min0: -10, max0: 10 },
    { t: 0.01, min0: -20, max0: 20 },
    { t: 0.02, min0: -30, max0: 30 },
  ]);
});

it("legt eine zweite Messdatei darüber, auch wenn sie kürzer ist", () => {
  const daten = zeilen("kraft_ist", [eine, kuerzere]);

  expect(daten[1]).toEqual({ t: 0.01, min0: -20, max0: 20, min1: -21, max1: 21 });
  expect(daten[2]).toEqual({ t: 0.02, min0: -30, max0: 30 });
});

it("gibt nichts zurück, wenn der Kanal fehlt oder die Vorschau noch lädt", () => {
  expect(zeilen("temperatur", [eine])).toEqual([]);
  expect(zeilen("kraft_ist", [undefined])).toEqual([]);
});
