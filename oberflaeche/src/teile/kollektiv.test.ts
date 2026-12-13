import { describe, expect, it } from "vitest";

import { belegterAusschnitt, matrix, mitten, type Kollektiv } from "./kollektiv";

// 21 Klassen von -10 000 bis 10 000 N, wie das Verzeichnis sie vorgibt
const klassen = Array.from({ length: 21 }, (_, i) => ({
  nummer: i + 1,
  untergrenze: (i - 10.5) * 1000,
  obergrenze: (i - 9.5) * 1000,
}));

// Vierzig gleich grosse Schwingspiele: 13 steigend, 27 fallend gezählt, dazu drei kleine
const kollektiv: Kollektiv = {
  signal: "kraft_ist",
  einheit: "N",
  grenzen_fassung: 1,
  klassen,
  zellen: [
    { von: 5, nach: 17, anzahl: 13 },
    { von: 17, nach: 5, anzahl: 27 },
    { von: 11, nach: 13, anzahl: 3 },
  ],
  summe: 43,
  messdateien: 1,
};

describe("matrix", () => {
  it("behält die Richtung, wenn nicht gefaltet wird", () => {
    const m = matrix(kollektiv, false);

    expect(m.anzahl.get(5)?.get(17)).toBe(13);
    expect(m.anzahl.get(17)?.get(5)).toBe(27);
    expect(m.groesste).toBe(27);
  });

  it("zählt gefaltet beide Richtungen zusammen: unterer Wert vor oberem", () => {
    const m = matrix(kollektiv, true);

    expect(m.anzahl.get(5)?.get(17)).toBe(40);
    expect(m.anzahl.get(17)).toBeUndefined();
    expect(m.anzahl.get(11)?.get(13)).toBe(3);
    expect(m.groesste).toBe(40);
  });

  it("verliert beim Falten kein Schwingspiel", () => {
    const summe = (gefaltet: boolean) =>
      [...matrix(kollektiv, gefaltet).anzahl.values()].flatMap((zeile) => [...zeile.values()]).reduce((a, b) => a + b, 0);

    expect(summe(true)).toBe(summe(false));
    expect(summe(true)).toBe(kollektiv.summe);
  });
});

it("nennt je Klasse den Wert in ihrer Mitte", () => {
  expect(mitten(kollektiv).get(5)).toBe(-6000);
  expect(mitten(kollektiv).get(17)).toBe(6000);
  expect(mitten(kollektiv).get(11)).toBe(0);
});

describe("belegterAusschnitt", () => {
  it("zeigt nur belegte Klassen mit einer Klasse Rand", () => {
    expect(belegterAusschnitt(matrix(kollektiv, false))).toEqual([4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]);
  });

  it("zeigt alle Klassen, wenn nichts gezählt ist", () => {
    expect(belegterAusschnitt(matrix({ ...kollektiv, zellen: [] }, false))).toHaveLength(21);
  });
});
