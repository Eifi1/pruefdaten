import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import {
  alsAusnahme,
  alsGrundregel,
  einheitenFuer,
  entwurfAus,
  grundregelVon,
  OHNE,
  unterschiedeAusnahme,
  unterschiedeGrundregel,
  WIE_REGEL,
  zeilenDerAusnahme,
} from "./regelentwurf";

const STAMMDATEN = ["pruefstand", "versuch_id", "lastzyklus"];

const DURALAB: Schemas["Messprogramm"] = {
  name: "DuraLab",
  gruppe: "raw",
  einheit_steht_in: null,
  kanaele: [
    { kanal: "t", signal: "zeit", pflicht: true, feste_einheit: null },
    { kanal: "F", signal: "kraft_ist", pflicht: true, feste_einheit: null },
    { kanal: "T", signal: "temperatur", pflicht: false, feste_einheit: null },
  ],
  ohne: [],
  stammdaten: { pruefstand: "Station", versuch_id: "Run" },
  herkunft: { id: 3, fassung: 1, freigegeben_von: "Grundstock", freigegeben_am: "2026-12-20T10:00:00Z", bemerkung: null },
  ausnahmen: [],
};

it("macht aus der geltenden Regel einen Entwurf und zurück dieselbe Regel", () => {
  const entwurf = entwurfAus(DURALAB, STAMMDATEN);

  expect(entwurf.stammdaten).toEqual({ pruefstand: "Station", versuch_id: "Run", lastzyklus: "" });
  expect(alsGrundregel(entwurf)).toEqual(grundregelVon(DURALAB));
  expect(unterschiedeGrundregel(grundregelVon(DURALAB), alsGrundregel(entwurf))).toEqual([]);
});

it("beschreibt, was ein Vorschlag an der Grundregel ändert", () => {
  const entwurf = entwurfAus(DURALAB, STAMMDATEN);
  entwurf.zeilen[2] = { kanal: "T", signal: OHNE, pflicht: false, festeEinheit: "" };
  entwurf.zeilen.push({ kanal: "s", signal: "weg", pflicht: false, festeEinheit: "m" }, { kanal: " ", signal: "weg", pflicht: false, festeEinheit: "" });
  entwurf.stammdaten.lastzyklus = "Seq";

  const neu = alsGrundregel(entwurf);

  expect(neu.kanaele).toEqual({ t: "zeit", F: "kraft_ist", s: "weg" }); // die leere Zeile fällt weg
  expect(neu.ohne).toEqual(["T"]);
  expect(unterschiedeGrundregel(grundregelVon(DURALAB), neu)).toEqual([
    "Kanal «s» neu: weg",
    "Kanal «T» entfällt (war temperatur)",
    "Nicht verwendet neu: «T»",
    "Feste Einheit «s» neu: m",
    "Dateikopf «lastzyklus» neu: Seq",
  ]);
});

it("hält in einer Ausnahme nur fest, was vom Programm abweicht", () => {
  const zeilen = zeilenDerAusnahme(DURALAB);
  expect(zeilen.map((z) => z.signal)).toEqual([WIE_REGEL, WIE_REGEL, WIE_REGEL]);
  zeilen[1] = { ...zeilen[1]!, festeEinheit: "kN" };
  zeilen[2] = { ...zeilen[2]!, signal: OHNE };
  zeilen.push({ kanal: "s_mm", signal: "weg", pflicht: false, festeEinheit: "" });

  const ausnahme = alsAusnahme(DURALAB, zeilen);

  expect(ausnahme).toEqual({ kanaele: { s_mm: "weg" }, ohne: ["T"], feste_einheiten: { F: "kN" } });
  expect(unterschiedeAusnahme(undefined, ausnahme)).toEqual([
    "Neue Ausnahme",
    "Kanal «s_mm» neu: weg",
    "Nicht verwendet neu: «T»",
    "Feste Einheit «F» neu: kN",
  ]);
  // Eine bestehende Ausnahme kommt so in die Zeilen zurück, wie sie gespeichert wurde
  const gespeichert = { pruefstand: "P3", ...ausnahme, herkunft: DURALAB.herkunft } as Schemas["AusnahmeAus"];
  expect(alsAusnahme(DURALAB, zeilenDerAusnahme(DURALAB, gespeichert))).toEqual(ausnahme);
});

it("bietet die Einheiten der Messgrösse eines Signals an", () => {
  const r = {
    signale: [{ signal: "kraft_ist", messgroesse: "Kraft", einheit: "N", rolle: "ist", art: "gemessen" }],
    umrechnungen: [
      { messgroesse: "Kraft", einheit: "N", faktor: 1, versatz: 0 },
      { messgroesse: "Kraft", einheit: "kN", faktor: 1000, versatz: 0 },
      { messgroesse: "Weg", einheit: "mm", faktor: 1, versatz: 0 },
    ],
  };

  expect(einheitenFuer("kraft_ist", r)).toEqual(["N", "kN"]);
  expect(einheitenFuer("zeit", r)).toEqual([]);
});
