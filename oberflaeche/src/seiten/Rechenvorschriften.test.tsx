import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeZugang } from "../api/client";
import { FRIEDA, gesperrt, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Rechenvorschriften } from "./Rechenvorschriften";

const STAND = {
  installiert: "1.1.0",
  geprueft: 12,
  betroffen: 9,
  nicht_nachgerechnet: 4,
  aenderungen: [
    { bezeichnung: "Steifigkeit", art: "geaendert" },
    { bezeichnung: "Regelgüte Druck", art: "neu" },
  ],
  versionen: [
    { version: "1.1.0", installiert: true, freigegeben_am: null, freigegeben_von: null, bemerkung: null, dateien: 0, quelltext: true, vorige: "1.0.0", aenderungen: [{ bezeichnung: "Leistung und Arbeit", art: "geaendert" }] },
    {
      version: "1.0.0",
      installiert: false,
      freigegeben_am: "2026-03-01T09:00:00Z",
      freigegeben_von: "Frieda Fachverantwortung",
      bemerkung: null,
      dateien: 9,
      quelltext: true,
      vorige: null,
      aenderungen: null,
    },
  ],
};

const FOLGEN = { "GET /api/rechenvorschriften/auswirkungen": [] };

it("zeigt, welche Version installiert und welche freigegeben ist", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  schnittstelle({ "GET /api/ich": PAUL, "GET /api/rechenvorschriften": STAND, ...FOLGEN });

  stelleAuf(<Rechenvorschriften />);

  expect(await screen.findByText("installiert")).toBeVisible();
  expect(screen.getByText("nicht freigegeben")).toBeVisible();
  expect(screen.getByText("Steifigkeit: geändert")).toBeVisible();
  expect(screen.getByText("Regelgüte Druck: neu")).toBeVisible();
  expect(screen.getByText("9 von 12 Dateien")).toBeVisible();
  expect(screen.getByText(/davon 4 noch nachzurechnen/)).toBeVisible();
  // Der Verlauf bleibt auch nach der Freigabe stehen und führt zum Vergleich des Quelltexts
  expect(screen.getByText("Leistung und Arbeit: geändert")).toBeVisible();
  expect(screen.getByRole("link", { name: "Quelltext vergleichen" })).toHaveAttribute("href", "/rechenvorschriften/1.1.0?gegen=1.0.0");
  // Prüfen darf ansehen, aber nicht freigeben
  expect(gesperrt(screen.getByRole("button", { name: /Freigeben/ }))).toBe(true);
});

it("nennt nach der Freigabe, wie viele Dateien noch ausstehen", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const [neu, alt] = STAND.versionen;
  const frei = { ...STAND, versionen: [{ ...neu, freigegeben_am: "2026-04-01T09:00:00Z" }, alt] };
  schnittstelle({ "GET /api/ich": PAUL, "GET /api/rechenvorschriften": frei, ...FOLGEN });

  stelleAuf(<Rechenvorschriften />);

  expect(await screen.findByText(/4 von 12 geprüften Dateien/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /Freigeben/ })).toBeNull();
});

it("gibt als Fachverantwortung eine Version mit Bemerkung frei", async () => {
  merkeZugang("fach-nur-lokal-00000");
  const gesehen = schnittstelle({
    "GET /api/ich": FRIEDA,
    "GET /api/rechenvorschriften": STAND,
    ...FOLGEN,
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
    zugang: "fach-nur-lokal-00000",
  });
});

it("spielt durch, was eine geänderte Rechnung auslösen würde", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/rechenvorschriften": STAND,
    "GET /api/rechenvorschriften/auswirkungen": [
      { name: "leistung", bezeichnung: "Leistung und Arbeit", braucht: ["kraft_ist"], dateien: 0, beispiel: null, versuche: [] },
      { name: "regelguete/druck", bezeichnung: "Regelgüte Druck", braucht: ["druck_soll", "druck_ist"], dateien: 3, beispiel: 7, versuche: [{ id: 5, name: "P5-V001" }] },
    ],
  });

  stelleAuf(<Rechenvorschriften />);

  await userEvent.selectOptions(await screen.findByLabelText("Rechnung"), "leistung");
  expect(screen.getByText(/Keine Datei im Bestand/)).toBeVisible();
  await userEvent.selectOptions(screen.getByLabelText("Rechnung"), "regelguete/druck");
  expect(screen.getByText("3 von 12 Dateien")).toBeVisible();
  expect(screen.getByRole("link", { name: "P5-V001" })).toHaveAttribute("href", "/versuche/5");
  expect(gesehen.every((a) => a.art === "GET")).toBe(true);
});
