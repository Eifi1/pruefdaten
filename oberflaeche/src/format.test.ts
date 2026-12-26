import { describe, expect, it } from "vitest";

import { dateiname, dauer, groesse, kurzePruefsumme, vor, zahl } from "./format";

describe("zahl", () => {
  it("zeigt so viele geltende Stellen, wie verlangt sind", () => {
    // Das Tausenderzeichen ist je nach Browser ein gerader oder ein typografischer Strich
    const gerade = (text: string) => text.replace("’", "'");
    expect(gerade(zahl(23228.4567, 5))).toBe("23'228");
    expect(zahl(0.260224, 4)).toBe("0.2602");
    expect(gerade(zahl(-6029.44, 5))).toBe("-6'029.4");
  });

  it("schreibt sehr kleine Werte als Zehnerpotenz statt als Reihe von Nullen", () => {
    expect(zahl(-0.000000000000052387)).toBe("-5.24e-14");
    expect(zahl(0)).toBe("0");
  });

  it("lässt einen fehlenden Wert leer", () => {
    expect(zahl(null)).toBe("–");
    expect(zahl(undefined)).toBe("–");
  });
});

describe("groesse", () => {
  it("wählt die passende Stufe", () => {
    expect(groesse(15)).toBe("15 B");
    expect(groesse(961_973)).toBe("962 kB");
    expect(groesse(1_760_000)).toBe("1.76 MB");
  });
});

describe("dauer", () => {
  it("rundet auf die passende Stufe", () => {
    expect(dauer(75_000)).toBe("75 s");
    expect(dauer(15 * 60_000)).toBe("15 min");
    expect(dauer(5 * 3_600_000)).toBe("5 h");
    expect(dauer(3 * 86_400_000)).toBe("3 Tage");
  });
});

describe("vor", () => {
  const jetzt = new Date("2026-03-04T12:00:00Z");

  it("nennt die Zeit in der Einheit, die passt", () => {
    expect(vor("2026-03-04T11:59:30Z", jetzt)).toBe("vor 30 s");
    expect(vor("2026-03-04T11:23:00Z", jetzt)).toBe("vor 37 min");
    expect(vor("2026-03-04T07:00:00Z", jetzt)).toBe("vor 5 h");
    expect(vor("2026-02-28T12:00:00Z", jetzt)).toBe("vor 4 Tagen");
  });

  it("kennt den Messrechner, der sich nie gemeldet hat", () => {
    expect(vor(null, jetzt)).toBe("nie");
  });
});

it("kürzt eine Prüfsumme auf zwölf Zeichen", () => {
  expect(kurzePruefsumme("383b6946f8175ddf30da74e9221578e0")).toBe("383b6946f817…");
});

it("nennt eine Messdatei ohne ihre Ordner", () => {
  expect(dateiname("rohdaten/P1/2026/03/04/P1-V001_0001.tdms")).toBe("P1-V001_0001.tdms");
  expect(dateiname("P1-V001_0001.tdms")).toBe("P1-V001_0001.tdms");
});
