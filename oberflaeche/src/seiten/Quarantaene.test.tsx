import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { merkeKennwort } from "../api/client";
import { gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { Quarantaene } from "./Quarantaene";

const FREMD = {
  id: 7,
  schluessel: "rohdaten/P4/2026/03/04/log_0001.tdms",
  name: "log_0001.tdms",
  pruefstand: "P4",
  versuch_id: null,
  versuch: null,
  lastzyklus: null,
  startzeit: null,
  status: "quarantaene",
  quarantaene_grund: "Keine Regel passt auf die Datei (Gruppen: Log)",
  fehler: null,
  geloescht: false,
  eingegangen_am: "2026-03-04T08:00:00Z",
  fassungen: 1,
  groesse_byte: 17000,
};
const GESTOERT = {
  ...FREMD,
  id: 9,
  name: "P1-V001_0003.tdms",
  pruefstand: "P1",
  status: "eingegangen",
  quarantaene_grund: null,
  fehler: "ConnectionError: Speicher nicht erreichbar",
};

function antworten(ich: object) {
  return {
    "GET /api/ich": ich,
    "GET /api/dateien?status=quarantaene": { gesamt: 1, zeilen: [FREMD] },
    "GET /api/dateien?status=fehlgeschlagen": { gesamt: 1, zeilen: [GESTOERT] },
    "POST /api/dateien/7/anstoss": { ...FREMD, status: "eingegangen" },
  };
}

it("nennt zu jeder Datei den Grund und trennt Quarantäne von technischem Fehler", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle(antworten(LEA));

  stelleAuf(<Quarantaene />);

  const quarantaene = await screen.findByRole("table", { name: "Dateien: quarantaene" });
  expect(within(quarantaene).getByText("Keine Regel passt auf die Datei (Gruppen: Log)")).toBeVisible();
  expect(within(quarantaene).getByRole("link", { name: "log_0001.tdms" })).toHaveAttribute("href", "/dateien/7");
  const fehler = await screen.findByRole("table", { name: "Dateien: fehlgeschlagen" });
  expect(within(fehler).getByText("ConnectionError: Speicher nicht erreichbar")).toBeVisible();
});

it("lässt nur die Rolle pruefen neu anstossen", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  const gesehen = schnittstelle(antworten(LEA));

  stelleAuf(<Quarantaene />);

  const tabelle = await screen.findByRole("table", { name: "Dateien: quarantaene" });
  const knopf = within(tabelle).getByRole("button", { name: /Erneut verarbeiten/ });
  expect(gesperrt(knopf)).toBe(true);
  await userEvent.click(knopf);
  expect(gesehen.filter((a) => a.art === "POST")).toEqual([]);
});

it("stösst als Prüfer die Datei neu an und liest danach den Stand neu", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  const gesehen = schnittstelle(antworten(PAUL));

  stelleAuf(<Quarantaene />);

  const tabelle = await screen.findByRole("table", { name: "Dateien: quarantaene" });
  // Der Knopf wird neu gezeichnet, sobald die Rollen der Person bekannt sind
  const knopf = () => within(tabelle).getByRole("button", { name: /Erneut verarbeiten/ });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  const vorher = gesehen.length;
  await userEvent.click(knopf());

  await waitFor(() =>
    expect(gesehen.filter((a) => a.art === "POST").map((a) => a.weg)).toEqual(["/api/dateien/7/anstoss"]),
  );
  expect(gesehen.find((a) => a.art === "POST")?.kennwort).toBe("pruefen-nur-lokal-00");
  await waitFor(() => expect(gesehen.slice(vorher).some((a) => a.weg.startsWith("/api/dateien?status="))).toBe(true));
});

it("lässt die ganze Quarantäne nach einer Rückfrage neu verarbeiten", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({ ...antworten(PAUL), "POST /api/quarantaene/anstoss": { dateien: [7, 8] } });
  stelleAuf(<Quarantaene />);

  await screen.findByRole("button", { name: "Alle neu verarbeiten" });
  // Der Knopf wird neu gezeichnet, sobald die Rollen der Person bekannt sind
  const knopf = () => screen.getByRole("button", { name: "Alle neu verarbeiten" });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());
  const rueckfrage = await screen.findByRole("alertdialog");
  expect(gesehen.filter((a) => a.weg === "/api/quarantaene/anstoss")).toEqual([]);
  await userEvent.click(within(rueckfrage).getByRole("button", { name: "Alle neu verarbeiten" }));

  expect(await screen.findByText("2 Dateien gehen noch einmal durch die Untersuchung.")).toBeVisible();
  await waitFor(() => expect(gesehen.some((a) => a.weg === "/api/quarantaene/anstoss")).toBe(true));
});

it("sperrt die ganze Quarantäne ohne die Rolle pruefen", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle(antworten(LEA));
  stelleAuf(<Quarantaene />);

  await waitFor(() => expect(gesperrt(screen.getByRole("button", { name: "Alle neu verarbeiten" }))).toBe(true));
});
