import { expect, it } from "vitest";

import { flach, vergleiche, type Kennwerte } from "./kennwerte";

function kennwerte(version: string, maximum: number, hauptfrequenz?: number): Kennwerte {
  return {
    herkunft: {
      datei_id: 2,
      schluessel: "rohdaten/P1/2026/03/04/P1-V001_0002.tdms",
      fassung: 1,
      sha256: "ab".repeat(32),
      version,
      freigegeben_am: null,
      berechnet_am: "2026-03-04T08:05:00Z",
      sichtbar: false,
    },
    datei: { dauer_s: 20, abtastrate_hz: 1000, anzahl_schwingspiele: 40, steifigkeit_n_je_mm: 23228, arbeit_j: null },
    kanaele: [
      {
        signal: "kraft_ist",
        messgroesse: "Kraft",
        einheit: "N",
        art: "gemessen",
        minimum: -6029,
        maximum,
        mittelwert: 0,
        anzahl_werte: 20000,
        zusatz: hauptfrequenz === undefined ? {} : { hauptfrequenz: { wert: hauptfrequenz, einheit: "Hz" } },
      },
    ],
    regelguete: [],
    gerechnet: [],
  };
}

it("legt alle Kennwerte einer Rechnung in eine Liste", () => {
  const werte = flach(kennwerte("1.0.0", 6020, 2));

  expect(werte.find((w) => w.schluessel === "kraft_ist.Maximum")).toMatchObject({ wert: 6020, einheit: "N" });
  expect(werte.find((w) => w.schluessel === "kraft_ist.hauptfrequenz")).toMatchObject({ wert: 2, einheit: "Hz" });
  expect(werte.find((w) => w.schluessel === "Messdatei.Arbeit")?.wert).toBeNull();
});

it("zeigt, worin sich zwei Rechnungen unterscheiden", () => {
  const zeilen = vergleiche(kennwerte("1.0.0", 6020), kennwerte("1.1.0", 6025, 2));
  const je = new Map(zeilen.map((z) => [z.schluessel, z]));

  expect(je.get("kraft_ist.Maximum")).toMatchObject({ wert: 6020, anderer: 6025, differenz: 5 });
  expect(je.get("kraft_ist.Minimum")?.differenz).toBe(0);
  // Ein Kennwert, den nur die neue Version kennt, steht in der alten leer
  expect(je.get("kraft_ist.hauptfrequenz")).toMatchObject({ wert: null, anderer: 2, differenz: null });
});
