import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeKennwort } from "../api/client";
import { FRIEDA, gesperrt, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Rechenvorschriften } from "./Rechenvorschriften";

const STAND = {
  installiert: "1.1.0",
  geprueft: 12,
  nicht_nachgerechnet: 9,
  versionen: [
    { version: "1.1.0", installiert: true, freigegeben_am: null, freigegeben_von: null, bemerkung: null, dateien: 3 },
    {
      version: "1.0.0",
      installiert: false,
      freigegeben_am: "2026-03-01T09:00:00Z",
      freigegeben_von: "Frieda Fachverantwortung",
      bemerkung: null,
      dateien: 9,
    },
  ],
};

it("zeigt, welche Version installiert und welche freigegeben ist", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  schnittstelle({ "GET /api/ich": PAUL, "GET /api/rechenvorschriften": STAND });

  stelleAuf(<Rechenvorschriften />);

  expect(await screen.findByText("installiert")).toBeVisible();
  expect(screen.getByText("nicht freigegeben")).toBeVisible();
  expect(screen.getByText(/9 von 12 geprüften Dateien/)).toBeVisible();
  // Prüfen darf ansehen, aber nicht freigeben
  expect(gesperrt(screen.getByRole("button", { name: /Freigeben/ }))).toBe(true);
});

it("gibt als Fachverantwortung eine Version mit Bemerkung frei", async () => {
  merkeKennwort("fach-nur-lokal-00000");
  const gesehen = schnittstelle({
    "GET /api/ich": FRIEDA,
    "GET /api/rechenvorschriften": STAND,
    "POST /api/rechenvorschriften/1.1.0/freigabe": STAND,
  });

  stelleAuf(<Rechenvorschriften />);

  const knopf = () => screen.getByRole("button", { name: /Freigeben/ });
  await screen.findByRole("button", { name: /Freigeben/ });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.type(screen.getByLabelText("Bemerkung zur Freigabe"), "Hysterese angepasst");
  await userEvent.click(knopf());

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")).toMatchObject({
    weg: "/api/rechenvorschriften/1.1.0/freigabe",
    inhalt: { bemerkung: "Hysterese angepasst" },
    kennwort: "fach-nur-lokal-00000",
  });
});
