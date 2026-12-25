import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { mitKollektiv } from "./kollektiv";

const signal = (name: string, messgroesse: string, rolle: string | null) =>
  ({ signal: name, messgroesse, rolle, einheit: "", art: "gemessen" }) as Schemas["SignalAus"];
const klasse = (messgroesse: string) => ({ messgroesse }) as Schemas["Klassierung"];

it("bietet an, was gemessen ist und Klassen hat, Ist vor Soll", () => {
  const regeln = {
    signale: [
      signal("kraft_soll", "Kraft", "soll"),
      signal("kraft_ist", "Kraft", "ist"),
      signal("drehmoment_soll", "Drehmoment", "soll"),
      signal("drehmoment_ist", "Drehmoment", "ist"),
      signal("temperatur", "Temperatur", "ist"),
    ],
    klassierungen: [klasse("Kraft"), klasse("Drehmoment")],
  };

  expect(mitKollektiv(regeln, ["kraft_ist", "drehmoment_soll", "drehmoment_ist", "temperatur"])).toEqual([
    { signal: "kraft_ist", name: "Kraft Ist" },
    { signal: "drehmoment_ist", name: "Drehmoment Ist" },
    { signal: "drehmoment_soll", name: "Drehmoment Soll" },
  ]);
});
