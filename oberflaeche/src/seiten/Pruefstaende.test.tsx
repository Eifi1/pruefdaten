import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import type { Simulation } from "../api/simulation";
import { fehlantwort, schnittstelle, stelleAuf } from "../test/hilfen";
import { Pruefstaende } from "./Pruefstaende";

const SIMULATION: Simulation = {
  pruefstaende: [
    {
      name: "P1",
      programm: "RigControl",
      versuch: "P1-V001",
      letzter_lastzyklus: 9,
      lastzyklen_geplant: 20,
      schreibt: null,
      stoerfaelle: ["normal", "regelabweichung", "nachlieferung"],
    },
    {
      name: "P4",
      programm: null,
      versuch: null,
      letzter_lastzyklus: null,
      lastzyklen_geplant: null,
      schreibt: null,
      stoerfaelle: ["fremd"],
    },
  ],
  stoerfaelle: {
    normal: "ein gewöhnlicher Lastzyklus",
    regelabweichung: "der Regler folgt dem Soll schlecht",
    nachlieferung: "der letzte Lastzyklus kommt noch einmal",
    fremd: "eine Datei eines fremden Programms",
  },
};

it("stösst einen Lastzyklus mit Störfall an", async () => {
  const gesehen = schnittstelle({
    "GET /simulation/": SIMULATION,
    "POST /simulation/lastzyklus": { pruefstand: "P1", versuch: "P1-V001", lastzyklen: [10, 11] },
  });
  stelleAuf(<Pruefstaende />);

  const tabelle = await screen.findByRole("table", { name: "Simulierte Prüfstände" });
  expect(within(tabelle).getByText("9 von 20")).toBeVisible();
  await userEvent.selectOptions(screen.getByLabelText("Störfall"), "regelabweichung");
  expect(screen.getByText("der Regler folgt dem Soll schlecht")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Schreiben lassen" }));

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toEqual({
    pruefstand: "P1",
    stoerfall: "regelabweichung",
    anzahl: 1,
    sekunden: 20,
    neuer_dauerlauf: false,
  });
  expect(await screen.findByText(/P1 schreibt die Lastzyklen 10, 11 von P1-V001/)).toBeVisible();
});

it("zeigt, was der Prüfstand ablehnt", async () => {
  schnittstelle({
    "GET /simulation/": SIMULATION,
    "POST /simulation/lastzyklus": fehlantwort(409, "P1 schreibt schon P1-V001_0010.tdms"),
  });
  stelleAuf(<Pruefstaende />);

  await userEvent.click(await screen.findByRole("button", { name: "Schreiben lassen" }));

  expect(await screen.findByText("P1 schreibt schon P1-V001_0010.tdms")).toBeVisible();
});

it("sagt, wenn es keine simulierten Prüfstände gibt", async () => {
  schnittstelle({ "GET /simulation/": fehlantwort(404, "Not Found") });
  stelleAuf(<Pruefstaende />);

  expect(await screen.findByText(/Es gibt sie nur in der Entwicklung/)).toBeVisible();
});
