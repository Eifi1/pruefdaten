import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { schnittstelle, stelleAuf } from "../test/hilfen";
import { Quelltext } from "./Quelltext";

const QUELLE: Schemas["Quelltext"] = {
  version: "1.0.0",
  herkunft: "abgelegt",
  abgelegt_am: "2026-12-19T20:00:00Z",
  weicht_ab: false,
  dateien: [
    { name: "auswertung.py", inhalt: '"""Alle Kennwerte."""\n\ndef auswerten(signale):\n    return 1\n' },
    {
      name: "regelguete.py",
      inhalt: '"""Regelgüte."""\n\n\ndef regelguete(soll, ist):\n    fehler = ist - soll\n    return fehler\n',
    },
  ],
  stellen: [
    { kennwert: "auswertung", bezeichnung: "Alle Kennwerte einer Messdatei", datei: "auswertung.py", name: "auswerten", von: 3, bis: 4 },
    { kennwert: "regelguete", bezeichnung: "Regelgüte: Abweichung und R²", datei: "regelguete.py", name: "regelguete", von: 4, bis: 6 },
  ],
};

function oeffne(weg: string, quelle: Schemas["Quelltext"] = QUELLE) {
  schnittstelle({ "GET /api/rechenvorschriften/1.0.0/quelltext": quelle });
  stelleAuf(
    <Routes>
      <Route path="/rechenvorschriften/:version" element={<Quelltext />} />
    </Routes>,
    weg,
  );
}

const markierte = (bereich: HTMLElement) =>
  [...bereich.querySelectorAll("[data-zeile]")]
    .filter((z) => z.className.includes("border-brand"))
    .map((z) => Number(z.getAttribute("data-zeile")));

it("öffnet den Quelltext an der Stelle, an der ein Kennwert gerechnet wird", async () => {
  oeffne("/rechenvorschriften/1.0.0?kennwert=regelguete");

  const code = await screen.findByRole("region", { name: "Quelltext regelguete.py" });
  expect(within(code).getByText("def regelguete(soll, ist):")).toBeVisible();
  expect(markierte(code)).toEqual([4, 5, 6]);
  expect(screen.getByText(/regelguete, Zeile 4 bis 6, hervorgehoben/)).toBeVisible();
  expect(screen.getByText(/festgehalten am 19.12.26/)).toBeVisible();
});

it("wechselt mit den Stellen und den Reitern die Datei", async () => {
  oeffne("/rechenvorschriften/1.0.0");

  // Ohne Wahl die erste Datei, nichts hervorgehoben
  const erste = await screen.findByRole("region", { name: "Quelltext auswertung.py" });
  expect(markierte(erste)).toEqual([]);
  await userEvent.click(screen.getByRole("link", { name: "Alle Kennwerte einer Messdatei" }));
  expect(markierte(screen.getByRole("region", { name: "Quelltext auswertung.py" }))).toEqual([3, 4]);

  await userEvent.click(screen.getByRole("link", { name: "regelguete.py" }));
  expect(markierte(screen.getByRole("region", { name: "Quelltext regelguete.py" }))).toEqual([]);
});

it("warnt, wenn der installierte Quelltext unter derselben Version anders ist", async () => {
  oeffne("/rechenvorschriften/1.0.0", { ...QUELLE, weicht_ab: true });

  expect(await screen.findByText(/hat aber einen anderen Quelltext/)).toBeVisible();
});

it("sagt, wenn eine ältere Version einen Kennwert noch nicht kennt", async () => {
  oeffne("/rechenvorschriften/1.0.0?kennwert=hauptfrequenz");

  expect(await screen.findByText(/rechnet «hauptfrequenz» noch nicht an einer eigenen Stelle/)).toBeVisible();
});
