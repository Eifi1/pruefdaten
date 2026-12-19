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
      laeuft_bis: null,
      haelt_an: false,
      stoerfaelle: ["normal", "regelabweichung", "nachlieferung"],
    },
    {
      name: "P4",
      programm: null,
      versuch: null,
      letzter_lastzyklus: null,
      lastzyklen_geplant: null,
      schreibt: null,
      laeuft_bis: null,
      haelt_an: false,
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
    stoerfall_ab: null,
    anzahl: 1,
    bis_zum_ende: false,
    sekunden: 20,
    pause_s: 10,
    neuer_dauerlauf: false,
    lastzyklen_geplant: 20,
  });
  expect(await screen.findByText(/P1 schreibt die Lastzyklen 10 bis 11 von P1-V001/)).toBeVisible();
});

it("lässt einen neuen Dauerlauf durchlaufen, mit Störfall ab einem Lastzyklus", async () => {
  const gesehen = schnittstelle({
    "GET /simulation/": SIMULATION,
    "POST /simulation/lastzyklus": { pruefstand: "P1", versuch: "P1-V002", lastzyklen: [1, 2, 3, 4, 5, 6] },
  });
  stelleAuf(<Pruefstaende />);

  await userEvent.click(await screen.findByRole("checkbox", { name: /Neuen Dauerlauf beginnen/ }));
  // Ein neuer Dauerlauf läuft von selbst bis zum Ende
  expect(screen.getByRole("radio", { name: "bis zum Ende" })).toBeChecked();
  const geplant = screen.getByLabelText("Geplante Lastzyklen");
  await userEvent.clear(geplant);
  await userEvent.type(geplant, "6{Tab}");
  expect(screen.getByText("Lastzyklus 1 bis 6, 6 insgesamt")).toBeVisible();
  await userEvent.selectOptions(screen.getByLabelText("Störfall"), "regelabweichung");
  await userEvent.type(screen.getByLabelText("Störfall ab Lastzyklus"), "4{Tab}");
  await userEvent.click(screen.getByRole("button", { name: "Schreiben lassen" }));

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toMatchObject({
    stoerfall: "regelabweichung",
    stoerfall_ab: 4,
    bis_zum_ende: true,
    neuer_dauerlauf: true,
    lastzyklen_geplant: 6,
  });
  expect(await screen.findByText(/P1 schreibt die Lastzyklen 1 bis 6 von P1-V002/)).toBeVisible();
});

it("hält einen laufenden Dauerlauf an", async () => {
  const laufend: Simulation = {
    ...SIMULATION,
    pruefstaende: [{ ...SIMULATION.pruefstaende[0]!, schreibt: "P1-V001_0010.tdms", laeuft_bis: 20 }],
  };
  const gesehen = schnittstelle({
    "GET /simulation/": laufend,
    "POST /simulation/anhalten": { ...laufend.pruefstaende[0], haelt_an: true },
  });
  stelleAuf(<Pruefstaende />);

  const tabelle = await screen.findByRole("table", { name: "Simulierte Prüfstände" });
  expect(within(tabelle).getByText(/läuft bis Lastzyklus 20/)).toBeVisible();
  await userEvent.click(within(tabelle).getByRole("button", { name: "Anhalten" }));

  await waitFor(() => expect(gesehen.find((a) => a.weg === "/simulation/anhalten")?.inhalt).toEqual({ pruefstand: "P1" }));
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
