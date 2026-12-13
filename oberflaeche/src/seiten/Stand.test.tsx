import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { merkeKennwort } from "../api/client";
import { gesperrt, LEA, schnittstelle, stelleAuf } from "../test/hilfen";
import { kontakt } from "../teile/kontakt";
import { Stand } from "./Stand";

describe("kontakt", () => {
  const jetzt = new Date("2026-03-04T12:00:00Z");

  it("stuft nach dem Alter des letzten Lebenszeichens ein", () => {
    expect(kontakt("2026-03-04T11:58:00Z", jetzt)).toBe("good");
    expect(kontakt("2026-03-04T11:20:00Z", jetzt)).toBe("attention");
    expect(kontakt("2026-03-04T08:00:00Z", jetzt)).toBe("problem");
    expect(kontakt(null, jetzt)).toBe("inactive");
  });
});

const STAND = {
  zeit: "2026-03-04T12:00:00Z",
  dateien: { geprueft: 10, quarantaene: 1, eingegangen: 2 },
  mit_loeschvermerk: 0,
  rueckstau: 1,
  fehlgeschlagen: [
    {
      datei_id: 9,
      schluessel: "rohdaten/P1/2026/03/04/P1-V001_0003.tdms",
      fehler: "ConnectionError: Speicher nicht erreichbar",
      fehler_am: "2026-03-04T11:50:00Z",
      fehlversuche: 4,
    },
  ],
  messrechner: [
    { pruefstand: "P1", letzter_kontakt: "2026-03-04T11:59:00Z", wartet_auf_quittung: 0 },
    { pruefstand: "P4", letzter_kontakt: null, wartet_auf_quittung: null },
  ],
  liegen_geblieben: [
    {
      pruefstand: "P1",
      datei: "P1-V001_0004.tdms.tmp",
      groesse_byte: 480000,
      letzte_aenderung: "2026-03-02T09:00:00Z",
      gemeldet_am: "2026-03-03T09:05:00Z",
    },
  ],
  letzter_abgleich: {
    id: 3,
    zeit: "2026-03-04T11:45:00Z",
    wer: "steuerung",
    nachverbucht: 1,
    nachquittiert: 0,
    fehlt_im_speicher: 0,
    wieder_da: 0,
    schluessel: {},
  },
  belegt_byte: 10_400_000,
  installierte_version: "1.1.0",
  version_freigegeben: false,
  nicht_nachgerechnet: 0,
};

it("zeigt, wo jemand hinsehen muss", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA, "GET /api/stand": STAND });

  stelleAuf(<Stand />);

  expect(await screen.findByText(/Rechenvorschrift 1.1.0 ist nicht freigegeben/)).toBeVisible();
  const fehler = screen.getByRole("table", { name: "Dateien mit technischem Fehler" });
  expect(within(fehler).getByRole("link", { name: "P1-V001_0003.tdms" })).toHaveAttribute("href", "/dateien/9");
  const liegen = screen.getByRole("table", { name: "Liegen gebliebene vorläufige Dateien" });
  expect(within(liegen).getByText("P1-V001_0004.tdms.tmp")).toBeVisible();
  const rechner = screen.getByRole("table", { name: "Letzter Kontakt je Messrechner" });
  expect(within(rechner).getByText("vor 60 s")).toBeVisible();
  expect(within(rechner).getByText("nie")).toBeVisible();
  expect(screen.getByText(/durch steuerung/)).toHaveTextContent("1 nachverbucht");
  // Lesen darf den Abgleich nicht auslösen
  expect(gesperrt(screen.getByRole("button", { name: /Jetzt abgleichen/ }))).toBe(true);
});
