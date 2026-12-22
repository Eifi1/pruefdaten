import { screen, within } from "@testing-library/react";
import { Route, Routes } from "react-router";
import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { gesperrt, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Vergleich } from "./Vergleich";
import { Vergleiche } from "./Vergleiche";

const VERGLEICH: Schemas["VergleichAus"] = {
  id: 7,
  kennung: "VB-0001",
  laeufe: [
    { versuch_id: 2, name: "P2-V001", pruefstand: "P2", pruefbericht: "Fassung 1 freigegeben", freigegeben: true },
    { versuch_id: 1, name: "P1-V001", pruefstand: "P1", pruefbericht: "nicht freigegeben", freigegeben: false },
  ],
  angelegt_am: "2026-12-22T08:00:00Z",
  angelegt_von: "Paul Prüfer",
  fassung: 1,
  stand: "freigegeben",
  aktuell: false,
};

it("listet die Vergleiche und sagt, wenn sich seit der Freigabe Daten geändert haben", async () => {
  schnittstelle({ "GET /api/vergleiche": [VERGLEICH] });
  stelleAuf(<Vergleiche />, "/vergleiche");

  const zeile = await screen.findByRole("row", { name: /VB-0001/ });
  expect(within(zeile).getByRole("link", { name: "VB-0001" })).toHaveAttribute("href", "/vergleiche/7");
  expect(within(zeile).getByText("freigegeben, Daten seither geändert")).toBeVisible();
});

it("zeigt am Vergleich, welcher Lauf eine neue Fassung verhindert", async () => {
  const hindernis = "Zu P1-V001 ist der aktuelle Prüfbericht nicht freigegeben";
  schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/vergleiche/7": VERGLEICH,
    "GET /api/vergleiche/7/pruefberichte": {
      berichte: [],
      hindernis,
      neu_sinnvoll: true,
      fertig: true,
      fehlend: "",
      ausstehend: [],
    } satisfies Schemas["Pruefberichte"],
  });
  stelleAuf(
    <Routes>
      <Route path="vergleiche/:vergleichId" element={<Vergleich />} />
    </Routes>,
    "/vergleiche/7",
  );

  expect(await screen.findByRole("heading", { name: "VB-0001" })).toBeVisible();
  expect(await screen.findByText(new RegExp(`${hindernis}\\. Erst danach`))).toBeVisible();
  expect(gesperrt(screen.getByRole("button", { name: "Vergleichsbericht erstellen" }))).toBe(true);
  const bezug = within(screen.getByRole("table", { name: "Verglichene Läufe" })).getByRole("row", { name: /P2-V001/ });
  expect(within(bezug).getByText("Bezug")).toBeVisible();
});
