import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { FRIEDA, gesperrt, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Regeln } from "./Regeln";

const HERKUNFT = { id: 1, fassung: 1, freigegeben_von: "Grundstock", freigegeben_am: "2026-12-20T10:00:00Z", bemerkung: null };

const RIG: Schemas["Messprogramm"] = {
  name: "RigControl",
  gruppe: "Messung",
  einheit_steht_in: "Einheit",
  kanaele: [
    { kanal: "Zeit_s", signal: "zeit", pflicht: true, feste_einheit: null },
    { kanal: "Kraft_Ist_N", signal: "kraft_ist", pflicht: true, feste_einheit: null },
    { kanal: "Temp_C", signal: "temperatur", pflicht: false, feste_einheit: null },
  ],
  ohne: [],
  stammdaten: { pruefstand: "Pruefstand", versuch_id: "Versuch" },
  herkunft: HERKUNFT,
  ausnahmen: [],
};

const VORSCHLAG: Schemas["RegelFassung"] = {
  id: 7,
  messprogramm: "RigControl",
  pruefstand: "P1",
  fassung: 1,
  stand: "vorschlag",
  grundregel: null,
  ausnahme: { kanaele: {}, ohne: ["Temp_C"], feste_einheiten: {} },
  vorgeschlagen_von: "Paul Prüfer",
  vorgeschlagen_am: "2026-12-21T08:00:00Z",
  freigegeben_von: null,
  freigegeben_am: null,
  bemerkung: "Fühler defekt",
};

function regeln(mehr: Partial<Schemas["Regeln"]> = {}): Schemas["Regeln"] {
  return {
    messprogramme: [RIG],
    vorschlaege: [],
    ohne_zuordnung: [],
    signale: [{ signal: "kraft_ist", messgroesse: "Kraft", einheit: "N", rolle: "ist", art: "gemessen" }],
    zuordenbar: ["zeit", "kraft_ist", "weg", "temperatur"],
    stammdaten: ["pruefstand", "versuch_id"],
    umrechnungen: [
      { messgroesse: "Kraft", einheit: "N", faktor: 1, versatz: 0 },
      { messgroesse: "Kraft", einheit: "kN", faktor: 1000, versatz: 0 },
    ],
    klassierungen: [],
    ...mehr,
  };
}

it("zeigt, welche Fassung gilt, und schlägt eine geänderte Regel vor", async () => {
  const gesehen = schnittstelle({
    "GET /api/regeln": regeln(),
    "GET /api/ich": PAUL,
    "POST /api/regeln/vorschlaege": { ...VORSCHLAG, pruefstand: null },
  });
  stelleAuf(<Regeln />);

  expect(await screen.findByText(/Fassung 1, freigegeben von Grundstock/)).toBeVisible();
  const karte = screen.getByRole("heading", { name: "RigControl" }).closest("div[class*='rounded']") as HTMLElement;
  await userEvent.click(within(karte).getAllByRole("button", { name: "Ändern" }).at(-1)!);
  const dialog = await screen.findByRole("dialog");
  await userEvent.selectOptions(within(dialog).getByLabelText("Signal von Temp_C"), "ohne");
  await userEvent.selectOptions(within(dialog).getByLabelText("Feste Einheit von Kraft_Ist_N"), "kN");
  const aenderungen = within(dialog).getByRole("region", { name: "Was sich ändert" });
  expect(aenderungen).toHaveTextContent("Kanal «Temp_C» entfällt (war temperatur)");
  expect(aenderungen).toHaveTextContent("Feste Einheit «Kraft_Ist_N» neu: kN");
  await userEvent.click(within(dialog).getByRole("button", { name: "Vorschlagen" }));

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toMatchObject({
    messprogramm: "RigControl",
    pruefstand: null,
    grundregel: {
      kanaele: { Zeit_s: "zeit", Kraft_Ist_N: "kraft_ist" },
      ohne: ["Temp_C"],
      feste_einheiten: { Kraft_Ist_N: "kN" },
    },
  });
});

it("Prüfen darf vorschlagen, freigeben nur die Fachverantwortung", async () => {
  schnittstelle({ "GET /api/regeln": regeln({ vorschlaege: [VORSCHLAG] }), "GET /api/ich": PAUL });
  stelleAuf(<Regeln />);

  const vorschlag = (await screen.findByRole("heading", { name: "RigControl an P1: Vorschlag für Fassung 1" })).closest(
    "div[class*='rounded']",
  ) as HTMLElement;
  expect(within(vorschlag).getByRole("list", { name: "Was sich an RigControl an P1 ändert" })).toHaveTextContent(
    "Nicht verwendet neu: «Temp_C»",
  );
  expect(gesperrt(within(vorschlag).getByRole("button", { name: "Freigeben" }))).toBe(true);
  expect(gesperrt(within(vorschlag).getByRole("button", { name: "Verwerfen" }))).toBe(false);
});

it("gibt einen Vorschlag frei und sagt, wie viele Dateien neu untersucht werden", async () => {
  const gesehen = schnittstelle({
    "GET /api/regeln": regeln({ vorschlaege: [VORSCHLAG] }),
    "GET /api/ich": FRIEDA,
    "POST /api/regeln/vorschlaege/7/freigabe": { regel: { ...VORSCHLAG, stand: "freigegeben" }, angestossen: 12 },
  });
  stelleAuf(<Regeln />);

  await userEvent.click(await screen.findByRole("button", { name: "Freigeben" }));
  const rueckfrage = await screen.findByRole("alertdialog");
  expect(rueckfrage).toHaveTextContent("RigControl an P1: Fassung 1 freigeben?");
  await userEvent.click(within(rueckfrage).getByRole("button", { name: "Freigeben" }));

  await waitFor(() => expect(gesehen.some((a) => a.weg === "/api/regeln/vorschlaege/7/freigabe")).toBe(true));
  expect(await screen.findByText("RigControl an P1: Fassung 1 gilt. 12 Dateien gehen noch einmal durch die Untersuchung.")).toBeVisible();
});

it("schlägt für eine Gruppe ohne Regel ein neues Messprogramm vor", async () => {
  schnittstelle({
    "GET /api/regeln": regeln({
      ohne_zuordnung: [{ messprogramm: null, gruppe: "Log", kanal: null, pruefstaende: ["P4"], dateien: 3, kanaele: ["load", "stroke"] }],
    }),
    "GET /api/ich": PAUL,
  });
  stelleAuf(<Regeln />);

  const tabelle = await screen.findByRole("table", { name: "Was keine Regel kennt" });
  await userEvent.click(within(tabelle).getByRole("button", { name: "Regel vorschlagen" }));

  const dialog = await screen.findByRole("dialog", { name: "Neues Messprogramm" });
  expect(within(dialog).getByLabelText("Gruppe in der Datei")).toHaveValue("Log");
  expect(within(dialog).getByLabelText("Kanal 1")).toHaveValue("load");
  expect(within(dialog).getByLabelText("Kanal 2")).toHaveValue("stroke");
});
