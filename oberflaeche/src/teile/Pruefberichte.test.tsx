import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeZugang, type Schemas } from "../api/client";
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
  freigegeben_kennung: null,
  freigegeben_rolle: null,
  bemerkung: null,
  sha256: null,
  weitergaben: [],
};
const FREIGEGEBEN: Schemas["PruefberichtAus"] = {
  ...ENTWURF,
  id: 11,
  nummer: 1,
  stand: "freigegeben",
  aktuell: false,
  freigegeben_am: "2026-12-21T08:00:00Z",
  freigegeben_von: "Frieda Fachverantwortung",
  freigegeben_kennung: "3f0c-frieda",
  freigegeben_rolle: "fachverantwortung",
  bemerkung: "ohne Befund",
  sha256: "ab".repeat(32),
};
const FERTIG: Daten = {
  berichte: [ENTWURF, FREIGEGEBEN],
  hindernis: null,
  neu_sinnvoll: false,
  fertig: true,
  fehlend: "",
  ausstehend: [],
};
const LAUF = { art: "versuche", id: 4, name: "P1-V002" } as const;

it("zeigt die Fassungen und lässt die Fachverantwortung den Entwurf freigeben", async () => {
  merkeZugang("fach-nur-lokal-00000");
  const gesehen = schnittstelle({ "GET /api/ich": FRIEDA, [`GET ${WEG}`]: FERTIG, "POST /api/pruefberichte/12/freigabe": FERTIG });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  const tabelle = await screen.findByRole("table", { name: "Fassungen" });
  expect(within(tabelle).getByText("Entwurf")).toBeVisible();
  expect(within(tabelle).getByText("ohne Befund")).toBeVisible();
  expect(within(tabelle).getByText(/Frieda Fachverantwortung \(fachverantwortung\)/)).toHaveAttribute("title", "Kennung 3f0c-frieda");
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
  merkeZugang("pruefen-nur-lokal-00");
  schnittstelle({ "GET /api/ich": PAUL, [`GET ${WEG}`]: FERTIG });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  const knopf = await screen.findByRole("button", { name: "Neue Fassung erstellen" });
  expect(gesperrt(knopf)).toBe(true);
  expect(gesperrt(screen.getByRole("button", { name: "Freigeben" }))).toBe(true);
});

it("erstellt einen Zwischenstand und zeigt, wenn der Satz scheitert", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const leer: Daten = { ...FERTIG, berichte: [], neu_sinnvoll: true, fertig: false, fehlend: "10–20" };
  schnittstelle({
    "GET /api/ich": PAUL,
    [`GET ${WEG}`]: leer,
    [`POST ${WEG}`]: { __status: 503, detail: "LuaLaTeX ist hier nicht installiert" },
  });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  expect(await screen.findByText(/Lastzyklus 10–20/)).toBeVisible();
  const knopf = () => screen.getByRole("button", { name: "Prüfbericht erstellen" });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());
  expect((await screen.findAllByText("LuaLaTeX ist hier nicht installiert")).length).toBeGreaterThan(0);
});

it("lässt ohne Rolle nur ansehen", async () => {
  merkeZugang("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA, [`GET ${WEG}`]: { ...FERTIG, neu_sinnvoll: true } });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  expect(gesperrt(await screen.findByRole("button", { name: "Neue Fassung erstellen" }))).toBe(true);
  expect(gesperrt(screen.getByRole("button", { name: "Fassung 1 als PDF herunterladen" }))).toBe(false);
});

const AN_KUNDEN: Daten = {
  ...FERTIG,
  berichte: [
    { ...FREIGEGEBEN, id: 13, nummer: 2, aktuell: true },
    {
      ...FREIGEGEBEN,
      weitergaben: [
        {
          id: 1,
          empfaenger: "Beispiel Antriebe AG",
          art: "weitergegeben",
          am: "2026-12-21",
          bemerkung: null,
          erfasst_am: "2026-12-21T09:00:00Z",
          erfasst_von: "Paul Prüfer",
        },
      ],
    },
  ],
  ausstehend: [{ empfaenger: "Beispiel Antriebe AG", hat: 1, gilt: 2 }],
};

it("zeigt, welchem Kunden die neue Fassung fehlt, und trägt die Weitergabe ein", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({
    "GET /api/ich": PAUL,
    [`GET ${WEG}`]: AN_KUNDEN,
    "GET /api/kunden": ["Beispiel Antriebe AG"],
    "POST /api/pruefberichte/13/weitergaben": FERTIG,
  });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  expect(await screen.findByText(/Fassung 2 fehlt noch: Beispiel Antriebe AG \(hat Fassung 1\)/)).toBeVisible();
  // Gültig ist nur die jüngste freigegebene
  const fassungen = screen.getByRole("table", { name: "Fassungen" });
  expect(within(within(fassungen).getByRole("row", { name: /Fassung 2/ })).getByText("freigegeben")).toBeVisible();
  expect(within(within(fassungen).getByRole("row", { name: /Fassung 1/ })).getByText("abgelöst")).toBeVisible();
  const form = screen.getByRole("form", { name: "Weitergabe eintragen" });
  const knopf = () => within(form).getByRole("button", { name: "Eintragen" });
  expect(gesperrt(knopf())).toBe(true);
  await waitFor(() => expect(within(form).getByLabelText("Kunde")).toBeEnabled());
  await userEvent.type(within(form).getByLabelText("Kunde"), "Beispiel Antriebe AG");
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));

  // Wer eine Fassung nicht weitergibt, sagt warum
  await userEvent.click(within(form).getByRole("radio", { name: "Nicht nötig" }));
  await waitFor(() => expect(gesperrt(knopf())).toBe(true));
  await userEvent.type(within(form).getByLabelText("Warum nicht nötig?"), "Werte gleich");
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")).toMatchObject({
    weg: "/api/pruefberichte/13/weitergaben",
    inhalt: { empfaenger: "Beispiel Antriebe AG", art: "nicht_noetig", bemerkung: "Werte gleich" },
  });
});

it("bietet die Weitergabe erst an, wenn eine Fassung freigegeben ist", async () => {
  schnittstelle({ "GET /api/ich": PAUL, [`GET ${WEG}`]: { ...FERTIG, berichte: [{ ...ENTWURF, nummer: 1 }] } });
  stelleAuf(<PruefberichteKarte reihe={LAUF} />);

  await screen.findByRole("table", { name: "Fassungen" });
  expect(screen.queryByRole("form", { name: "Weitergabe eintragen" })).toBeNull();
});
