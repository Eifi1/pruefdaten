import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { ZEILE } from "../test/beispiele";
import { schnittstelle, stelleAuf } from "../test/hilfen";
import { Dateien } from "./Dateien";

const QUARANTAENE = {
  ...ZEILE,
  id: 2,
  name: "log_0001.tdms",
  schluessel: "rohdaten/P4/2026/03/04/log_0001.tdms",
  pruefstand: "P4",
  versuch_id: null,
  versuch: null,
  lastzyklus: null,
  status: "quarantaene",
};

it("listet die Dateien mit Weg und Status und blättert über die Schnittstelle", async () => {
  const gesehen = schnittstelle({
    "GET /api/dateien": { zeilen: [ZEILE, QUARANTAENE], gesamt: 120 },
    "GET /api/pruefstaende": [],
  });
  stelleAuf(<Dateien />, "/dateien");

  const tabelle = await screen.findByRole("table", { name: "Messdateien" });
  expect(within(tabelle).getByRole("link", { name: "P1-V001_0001.tdms" })).toHaveAttribute("href", "/dateien/1");
  expect(within(tabelle).getByRole("link", { name: "P1-V001" })).toHaveAttribute("href", "/versuche/1");
  expect(within(tabelle).getByText("Quarantäne")).toBeVisible();
  expect(tabelle.querySelectorAll('[data-variant="dots"]')).toHaveLength(2); // je Datei ihr Weg

  await userEvent.click(screen.getByRole("button", { name: /Nächste Seite|Weiter|Next/i }));

  await waitFor(() => expect(gesehen.some((a) => a.weg.startsWith("/api/dateien") && a.weg.includes("seite=2"))).toBe(true));
});
