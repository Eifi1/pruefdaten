import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { merkeZugang } from "../api/client";
import { gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { enden, flaechen, konvergenz, kraftWeg, ueberhoehung } from "../teile/fe";
import { FeRechnung } from "./FeRechnung";
import { FeRechnungen } from "./FeRechnungen";

type Verlauf = Schemas["FeVerlauf"];

const RECHNUNG: Verlauf["rechnung"] = {
  id: 7,
  name: "Zug und zurück",
  weg_mm: 0.6,
  rueckweg_mm: -0.3,
  netz: "mittel",
  kleinste_weite: 0.00001,
  status: "rechnet",
  solver: "CalculiX 2.17",
  rechnet_auf: "dieser Rechner",
  fehler: null,
  angelegt_am: "2026-12-28T09:00:00Z",
  angelegt_von: "Paul Prüfer",
  begonnen_am: "2026-12-28T09:00:05Z",
  gemeldet_am: "2026-12-28T09:00:20Z",
  beendet_am: null,
  abbruch_von: null,
  schritte: 2,
  modellzeit: 1,
  modellzeit_gesamt: 2,
  iterationen: 5,
};

const iteration = (nummer: number, schritt: number, inkrement: number, versuch: number, i: number, kraft: number) => ({
  nummer,
  schritt,
  inkrement,
  versuch,
  iteration: i,
  kontaktelemente: 0,
  restkraft_prozent: kraft,
  korrektur_prozent: 10,
  restkraft_knoten: 5,
  restkraft_richtung: 3,
});
const inkrement = (nummer: number, n: number, versuch: number, konvergiert: boolean, iterationen: number, modellzeit: number) => ({
  nummer,
  schritt: 1,
  inkrement: n,
  versuch,
  konvergiert,
  iterationen,
  modellzeit,
  schrittzeit: modellzeit,
  weite: 0.5,
  zeit: "2026-12-28T09:00:10Z",
  zustand: konvergiert ? { kraft_n: 20_000 * modellzeit, weg_mm: 0.6 * modellzeit, spannung_mpa: 400, dehnung_prozent: 1.5 } : null,
});

/** Schritt 1 ist fertig, mit einem verworfenen Versuch. In Schritt 2 läuft das erste Inkrement. */
const VERLAUF: Verlauf = {
  rechnung: RECHNUNG,
  iterationen: [
    iteration(1, 1, 1, 1, 1, 0),
    iteration(2, 1, 2, 1, 1, 1700),
    iteration(3, 1, 2, 2, 1, 20),
    iteration(4, 1, 2, 2, 2, 0.1),
    iteration(5, 2, 1, 1, 1, 50),
  ],
  inkremente: [inkrement(1, 1, 1, true, 1, 0.5), inkrement(2, 2, 1, false, 1, 0.5), inkrement(3, 2, 2, true, 2, 1)],
  felder: [
    {
      schritt: 1,
      modellzeit: 1,
      je_reihe: 2,
      punkte: [
        { x: -5, z: 0, ux: 0, uz: 0, spannung_mpa: 100 },
        { x: 5, z: 0, ux: 0, uz: 0, spannung_mpa: 100 },
        { x: -5, z: 60, ux: 0, uz: 0.6, spannung_mpa: 300 },
        { x: 5, z: 60, ux: 0, uz: 0.6, spannung_mpa: 300 },
      ],
    },
  ],
  groesste_restkraft: { nummer: 5, x: -5, y: 5, z: 30 },
  grenze_restkraft_prozent: 0.5,
  grenze_korrektur_prozent: 1,
};

const seite = (
  <Routes>
    <Route path="fe-rechnungen" element={<FeRechnungen />} />
    <Route path="fe-rechnungen/:rechnungId" element={<FeRechnung />} />
  </Routes>
);

it("weiss, nach welcher Iteration ein Inkrement, ein Schritt oder ein Versuch endete", () => {
  expect(enden(VERLAUF).map((e) => [e.nach, e.art])).toEqual([
    [1, "inkrement"],
    [2, "verworfen"],
    [4, "schritt"],
  ]);
  // Mitten im Schritt ist das letzte Inkrement noch nicht sein Ende
  const vorher = { rechnung: { ...RECHNUNG, modellzeit: 0.5 }, inkremente: VERLAUF.inkremente.slice(0, 1) };
  expect(enden(vorher).map((e) => e.art)).toEqual(["inkrement"]);
});

it("lässt auf der logarithmischen Achse eine Null weg", () => {
  expect(konvergenz(VERLAUF).map((p) => p.restkraft)[0]).toBeUndefined();
  expect(konvergenz(VERLAUF)[3].restkraft).toBeCloseTo(-1);
});

it("rechnet Kraft über Weg nur aus konvergierten Inkrementen, von null an", () => {
  expect(kraftWeg(VERLAUF)).toEqual([
    { weg: 0, kraft: 0 },
    { weg: 0.3, kraft: 10 },
    { weg: 0.6, kraft: 20 },
  ]);
  expect(kraftWeg({ inkremente: [] })).toEqual([]);
});

it("überhöht kleine Verformungen und verkleinert grosse nie", () => {
  const [feld] = VERLAUF.felder;
  expect(ueberhoehung(feld.punkte)).toBe(5);
  expect(ueberhoehung(feld.punkte.map((p) => ({ ...p, uz: -40 })))).toBe(1);
  expect(ueberhoehung(feld.punkte.map((p) => ({ ...p, uz: 0 })))).toBe(1);
  expect(flaechen(feld, 5)).toEqual([{ ecken: [[0, -5], [0, 5], [63, 5], [63, -5]], spannung: 200 }]);
});

it("zeigt Fortschritt, fertige Schritte und verworfene Versuche", async () => {
  merkeZugang("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA, "GET /api/fe-rechnungen/7": VERLAUF });

  stelleAuf(seite, "/fe-rechnungen/7");

  expect(await screen.findByText("Schritt 2 von 2, Inkrement 1, Iteration 1")).toBeVisible();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
  const schritte = within(screen.getByRole("list", { name: "Schritte" }));
  expect(schritte.getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Schritt 1: fertig", "Schritt 2: rechnet"]);
  const tabelle = within(screen.getByRole("table", { name: "Inkremente" }));
  expect(tabelle.getByText("verworfen")).toBeVisible();
  expect(tabelle.getByText("Schritt fertig")).toBeVisible();
  expect(screen.getByText(/Knoten 5, Richtung z, bei x -5, y 5, z 30 mm/)).toBeVisible();
  expect(screen.getByRole("img", { name: "Prüfkörper nach Schritt 1, Verformung 5-fach" })).toBeVisible();
  // Lesen darf zusehen, aber nicht abbrechen
  expect(gesperrt(screen.getByRole("button", { name: /abbrechen/ }))).toBe(true);
});

it("nennt den Grund, wenn der Solver aufgibt, und bietet kein Abbrechen mehr an", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const fehler = "*ERROR: increment size smaller than minimum";
  schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/fe-rechnungen/7": { ...VERLAUF, rechnung: { ...RECHNUNG, status: "gescheitert", fehler } },
  });

  stelleAuf(seite, "/fe-rechnungen/7");

  expect(await screen.findByText(fehler)).toBeVisible();
  expect(screen.queryByRole("button", { name: /abbrechen/ })).toBeNull();
});

it("startet eine Rechnung und öffnet sie", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/fe-rechnungen": [],
    "GET /api/fe-rechnungen/7": VERLAUF,
    "POST /api/fe-rechnungen": VERLAUF,
  });

  stelleAuf(seite, "/fe-rechnungen");

  // Das Kit baut den Knopf neu, sobald der Grund wegfällt: darum jedes Mal neu suchen
  const knopf = () => screen.getByRole("button", { name: /Rechnen/ });
  await screen.findByRole("button", { name: /Rechnen/ });
  expect(gesperrt(knopf())).toBe(true);
  await userEvent.type(screen.getByRole("textbox", { name: /Name/ }), "Zug und zurück");
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());

  expect(await screen.findByRole("heading", { name: "Zug und zurück" })).toBeVisible();
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toEqual({
    name: "Zug und zurück",
    weg_mm: 0.6,
    rueckweg_mm: -0.3,
    netz: "mittel",
    kleinste_weite: 0.00001,
  });
});
