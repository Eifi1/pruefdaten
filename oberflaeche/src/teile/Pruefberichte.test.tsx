import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeKennwort, type Schemas } from "../api/client";
import { FRIEDA, gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { PruefberichteKarte } from "./Pruefberichte";

type Daten = Schemas["Pruefberichte"];
const WEG = "/api/versuche/4/pruefberichte";

const ENTWURF: Schemas["PruefberichtAus"] = {
  id: 12,
  nummer: 2,
  stand: "entwurf",
  aktuell: true,
  vorlage: "1",
  erstellt_am: "2026-12-22T08:00:00Z",
  erstellt_von: "steuerung",
  freigegeben_am: null,
  freigegeben_von: null,
  bemerkung: null,
  sha256: null,
};
const FREIGEGEBEN: Schemas["PruefberichtAus"] = {
  ...ENTWURF,
  id: 11,
  nummer: 1,
  stand: "freigegeben",
  aktuell: false,
  freigegeben_am: "2026-12-21T08:00:00Z",
  freigegeben_von: "Frieda Fachverantwortung",
  bemerkung: "ohne Befund",
  sha256: "ab".repeat(32),
};
const FERTIG: Daten = { berichte: [ENTWURF, FREIGEGEBEN], moeglich: true, neu_sinnvoll: false, fertig: true, fehlend: "" };

it("zeigt die Fassungen und lässt die Fachverantwortung den Entwurf freigeben", async () => {
  merkeKennwort("fach-nur-lokal-00000");
  const gesehen = schnittstelle({ "GET /api/ich": FRIEDA, [`GET ${WEG}`]: FERTIG, "POST /api/pruefberichte/12/freigabe": FERTIG });
  stelleAuf(<PruefberichteKarte versuchId={4} versuch="P1-V002" />);

  const tabelle = await screen.findByRole("table", { name: "Prüfberichte" });
  expect(within(tabelle).getByText("Entwurf")).toBeVisible();
  expect(within(tabelle).getByText("ohne Befund")).toBeVisible();
  const form = screen.getByRole("form", { name: "Fassung 2 freigeben" });
  // Mit der Rolle stellt das ui-kit den Knopf neu auf, darum jedes Mal neu suchen
  const knopf = () => within(form).getByRole("button", { name: "Freigeben" });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.type(within(form).getByLabelText("Bemerkung zur Freigabe von Fassung 2"), " geprüft ");
  await userEvent.click(knopf());

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")).toMatchObject({
    weg: "/api/pruefberichte/12/freigabe",
    inhalt: { bemerkung: "geprüft" },
  });
});

it("sperrt das Erstellen, solange die jüngste Fassung aktuell ist, und sagt warum", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  schnittstelle({ "GET /api/ich": PAUL, [`GET ${WEG}`]: FERTIG });
  stelleAuf(<PruefberichteKarte versuchId={4} versuch="P1-V002" />);

  const knopf = await screen.findByRole("button", { name: "Neue Fassung erstellen" });
  expect(gesperrt(knopf)).toBe(true);
  expect(gesperrt(screen.getByRole("button", { name: "Freigeben" }))).toBe(true);
});

it("erstellt einen Zwischenstand und zeigt, wenn der Satz scheitert", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  const leer: Daten = { berichte: [], moeglich: true, neu_sinnvoll: true, fertig: false, fehlend: "10–20" };
  schnittstelle({
    "GET /api/ich": PAUL,
    [`GET ${WEG}`]: leer,
    [`POST ${WEG}`]: { __status: 503, detail: "LuaLaTeX ist hier nicht installiert" },
  });
  stelleAuf(<PruefberichteKarte versuchId={4} versuch="P1-V002" />);

  expect(await screen.findByText(/Lastzyklus 10–20/)).toBeVisible();
  const knopf = () => screen.getByRole("button", { name: "Prüfbericht erstellen" });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());
  expect((await screen.findAllByText("LuaLaTeX ist hier nicht installiert")).length).toBeGreaterThan(0);
});

it("lässt ohne Rolle nur ansehen", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA, [`GET ${WEG}`]: { ...FERTIG, neu_sinnvoll: true } });
  stelleAuf(<PruefberichteKarte versuchId={4} versuch="P1-V002" />);

  expect(gesperrt(await screen.findByRole("button", { name: "Neue Fassung erstellen" }))).toBe(true);
  expect(gesperrt(screen.getByRole("button", { name: "Fassung 1 als PDF herunterladen" }))).toBe(false);
});
