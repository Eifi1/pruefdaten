import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { fehlantwort, gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Versuche } from "./Versuche";

function versuch(id: number, vergleichbar = true): Schemas["VersuchZeile"] {
  return {
    id,
    name: `P1-V00${id}`,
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
    vergleichbar,
  };
}

/** Der Kasten in der Zeile. Das ui-kit nennt alle gleich, darum über die Zeile. */
const kasten = async (id: number) =>
  within(await screen.findByRole("row", { name: new RegExp(`P1-V00${id}`) })).getByRole("checkbox");
const knopf = () => screen.getByRole("button", { name: "Vergleich als PDF" });

beforeEach(() => {
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
});

it("vergleicht die angekreuzten Läufe, der zuerst gewählte ist der Bezug", async () => {
  const gesehen = schnittstelle({ "GET /api/versuche": [1, 2, 3].map((n) => versuch(n)), "GET /api/vergleich/pdf": {} });
  stelleAuf(<Versuche />, "/versuche");

  await userEvent.click(await kasten(3));
  expect(gesperrt(knopf())).toBe(true);
  await userEvent.click(await kasten(1));
  expect(screen.getByText(/Bezug ist P1-V003/)).toBeVisible();
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());

  await waitFor(() => expect(gesehen.at(-1)?.weg).toBe("/api/vergleich/pdf?versuch_id=3&versuch_id=1"));
});

it("lässt höchstens sechs Läufe zu und keinen ohne freigegebene Kennwerte", async () => {
  schnittstelle({ "GET /api/versuche": [...[1, 2, 3, 4, 5, 6, 7].map((n) => versuch(n)), versuch(8, false)] });
  stelleAuf(<Versuche />, "/versuche");

  const tabelle = await screen.findByRole("table", { name: "Versuche" });
  expect(within(tabelle).getByRole("link", { name: "P1-V008" })).toHaveAttribute("href", "/versuche/8");
  expect(within(screen.getByRole("row", { name: /P1-V008/ })).queryByRole("checkbox")).toBeNull();
  for (const n of [1, 2, 3, 4, 5, 6]) await userEvent.click(await kasten(n));
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(await kasten(7));

  await waitFor(() => expect(gesperrt(knopf())).toBe(true));
});

it("sagt, warum ein Vergleich nicht entstanden ist", async () => {
  schnittstelle({
    "GET /api/versuche": [versuch(1), versuch(2)],
    "GET /api/vergleich/pdf": fehlantwort(503, "LuaLaTeX ist hier nicht installiert"),
  });
  stelleAuf(<Versuche />, "/versuche");

  await userEvent.click(await kasten(1));
  await userEvent.click(await kasten(2));
  await userEvent.click(knopf());

  expect((await screen.findAllByText(/LuaLaTeX ist hier nicht installiert/)).length).toBeGreaterThan(0);
});

it("legt den Vergleich als Bericht ab und sagt, wenn ein Prüfbericht noch nicht freigegeben ist", async () => {
  const gesehen = schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/versuche": [versuch(1), versuch(2)],
    "POST /api/vergleiche": fehlantwort(409, "Zu P1-V001 ist der aktuelle Prüfbericht nicht freigegeben"),
  });
  stelleAuf(<Versuche />, "/versuche");

  await userEvent.click(await kasten(2));
  await userEvent.click(await kasten(1));
  const ablegen = () => screen.getByRole("button", { name: "Als Bericht ablegen" });
  await waitFor(() => expect(gesperrt(ablegen())).toBe(false));
  await userEvent.click(ablegen());

  expect((await screen.findAllByText(/Zu P1-V001 ist der aktuelle Prüfbericht nicht freigegeben/)).length).toBeGreaterThan(0);
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toEqual({ versuch_ids: [2, 1] });
  // Ist der Prüfbericht freigegeben, geht es ohne Neuladen weiter
  expect(gesperrt(ablegen())).toBe(false);
});

it("lässt ohne die Rolle pruefen nur ansehen, nicht ablegen", async () => {
  schnittstelle({ "GET /api/ich": LEA, "GET /api/versuche": [versuch(1), versuch(2)] });
  stelleAuf(<Versuche />, "/versuche");

  await userEvent.click(await kasten(1));
  await userEvent.click(await kasten(2));
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  expect(gesperrt(screen.getByRole("button", { name: "Als Bericht ablegen" }))).toBe(true);
});
