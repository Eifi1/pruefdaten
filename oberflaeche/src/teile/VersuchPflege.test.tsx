import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeKennwort, type Schemas } from "../api/client";
import { FRIEDA, gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Aenderungen, GrenzenPflege, StammdatenKarte } from "./VersuchPflege";

const VERSUCH: Schemas["VersuchZeile"] = {
  id: 1,
  name: "P1-V001",
  auftrag: "A-2026-017",
  projekt: "PR-101",
  pruefling: "PL-4711",
  lastzyklen_geplant: 20,
  pruefstand: "P1",
  messprogramm: "RigControl",
  dateien: 9,
  geprueft: 9,
  quarantaene: 0,
  erster_start: null,
  letzter_start: null,
  vergleichbar: true,
};

it("schickt beim Berichtigen nur, was sich geändert hat", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({ "GET /api/ich": PAUL, "PATCH /api/versuche/1": VERSUCH });
  stelleAuf(<StammdatenKarte v={VERSUCH} />);

  const knopf = () => screen.getByRole("button", { name: "Stammdaten berichtigen" });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());
  const auftrag = screen.getByLabelText("Auftrag");
  await userEvent.clear(auftrag);
  await userEvent.type(auftrag, "A-2026-099");
  await userEvent.click(screen.getByRole("button", { name: "Speichern" }));

  await waitFor(() => expect(gesehen.some((a) => a.art === "PATCH")).toBe(true));
  expect(gesehen.find((a) => a.art === "PATCH")?.inhalt).toEqual({ auftrag: "A-2026-099" });
});

it("lässt Stammdaten nur mit der Rolle pruefen berichtigen", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA });
  stelleAuf(<StammdatenKarte v={VERSUCH} />);

  await screen.findByText("A-2026-017");
  expect(gesperrt(screen.getByRole("button", { name: "Stammdaten berichtigen" }))).toBe(true);
});

it("setzt eine eigene Grenze und nimmt sie wieder zurück", async () => {
  merkeKennwort("fach-nur-lokal-00000");
  const eigen = { regelkreis: "kraft", r2_mindestens: 0.999, abweichung_hoechstens: 0.05, eigen: true };
  const gesehen = schnittstelle({
    "GET /api/ich": FRIEDA,
    "PUT /api/versuche/1/grenzen/kraft": [],
    "DELETE /api/versuche/1/grenzen/kraft": [],
  });
  stelleAuf(<GrenzenPflege versuchId={1} grenzen={[eigen]} />);

  const form = await screen.findByRole("form", { name: "Grenzen für kraft" });
  const r2 = within(form).getByLabelText("R² mindestens");
  await waitFor(() => expect(r2).toBeEnabled());
  await userEvent.clear(r2);
  await userEvent.type(r2, "0.9995");
  await userEvent.tab();
  await userEvent.click(within(form).getByRole("button", { name: "Setzen" }));
  await userEvent.click(within(form).getByRole("button", { name: "Übliche Grenze" }));

  await waitFor(() => expect(gesehen.filter((a) => a.art !== "GET")).toHaveLength(2));
  const [setzen, zurueck] = gesehen.filter((a) => a.art !== "GET");
  expect([setzen.art, setzen.inhalt]).toEqual(["PUT", { r2_mindestens: 0.9995, abweichung_hoechstens: 0.05 }]);
  expect([zurueck.art, zurueck.inhalt]).toEqual(["DELETE", undefined]);
});

it("zeigt die Berichtigungen mit vorher und nachher", async () => {
  schnittstelle({
    "GET /api/versuche/1/aenderungen": [
      { zeit: "2026-12-19T10:00:00Z", wer: "Paul Prüfer", feld: "auftrag", alt: "A-2026-017", neu: "A-2026-099" },
    ],
  });
  stelleAuf(<Aenderungen versuchId={1} />);

  const tabelle = await screen.findByRole("table", { name: "Berichtigungen am Versuch" });
  expect(within(tabelle).getByText("Auftrag")).toBeVisible();
  expect(within(tabelle).getByText("A-2026-099")).toBeVisible();
});
