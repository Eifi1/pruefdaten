import { screen, waitFor } from "@testing-library/react";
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

const AELTER: Schemas["Quelltext"] = {
  ...QUELLE,
  version: "0.9.0",
  dateien: [
    QUELLE.dateien[0]!,
    { name: "regelguete.py", inhalt: '"""Regelgüte."""\n\n\ndef regelguete(soll, ist):\n    return ist - soll\n' },
  ],
};

function oeffne(weg: string, quelle: Schemas["Quelltext"] = QUELLE) {
  const versionen = [
    { version: "1.0.0", installiert: true, freigegeben_am: null, freigegeben_von: null, bemerkung: null, dateien: 3, quelltext: true },
    { version: "0.9.0", installiert: false, freigegeben_am: null, freigegeben_von: null, bemerkung: null, dateien: 0, quelltext: true },
  ];
  schnittstelle({
    "GET /api/rechenvorschriften/1.0.0/quelltext": quelle,
    "GET /api/rechenvorschriften/0.9.0/quelltext": AELTER,
    "GET /api/rechenvorschriften": { installiert: "1.0.0", geprueft: 3, betroffen: 0, nicht_nachgerechnet: 0, aenderungen: [], versionen },
  });
  stelleAuf(
    <Routes>
      <Route path="/rechenvorschriften/:version" element={<Quelltext />} />
    </Routes>,
    weg,
  );
}

/** Der Text des Codes, wie er im Baustein steht: Die Farben teilen eine Zeile in Stücke. */
const code = () => document.body.textContent ?? "";
/** Was der Baustein dem Bildschirmleser über die hervorgehobenen Zeilen sagt. Die Testhilfe
 *  lädt die Texte des Kits nicht, sie stehen darum auf Englisch. */
const hervorgehoben = (von: number, bis: number) => `Lines ${von} to ${bis} highlighted`;

it("öffnet den Quelltext an der Stelle, an der ein Kennwert gerechnet wird", async () => {
  oeffne("/rechenvorschriften/1.0.0?kennwert=regelguete");

  await waitFor(() => expect(code()).toContain("def regelguete(soll, ist):"));
  expect(screen.getByRole("region", { name: "regelguete.py" })).toHaveTextContent(hervorgehoben(4, 6));
  expect(screen.getByText(/regelguete, Zeile 4 bis 6, hervorgehoben/)).toBeVisible();
  expect(screen.getByText(/festgehalten am 19.12.26/)).toBeVisible();
});

it("wechselt mit den Stellen und den Dateien", async () => {
  oeffne("/rechenvorschriften/1.0.0");

  // Ohne Wahl die erste Datei, nichts hervorgehoben
  await waitFor(() => expect(code()).toContain("def auswerten(signale):"));
  expect(code()).not.toContain("highlighted");
  await userEvent.click(screen.getByRole("link", { name: "Alle Kennwerte einer Messdatei" }));
  expect(await screen.findByText(hervorgehoben(3, 4))).toBeInTheDocument();

  await userEvent.click(screen.getByRole("link", { name: "regelguete.py" }));
  await waitFor(() => expect(code()).toContain("fehler = ist - soll"));
  expect(code()).not.toContain("highlighted");
});

it("stellt eine ältere Version daneben, die ältere zuerst", async () => {
  oeffne("/rechenvorschriften/1.0.0?datei=regelguete.py&gegen=0.9.0");

  expect(await screen.findByText("regelguete.py, 0.9.0 → 1.0.0")).toBeVisible();
  expect(screen.getByText("1 von 2 Dateien unterscheiden sich zwischen Version 0.9.0 und 1.0.0.")).toBeVisible();
  expect(screen.getByText("geändert")).toBeVisible();
  // Eine Stelle wählen behält den Vergleich
  expect(screen.getByRole("link", { name: "Alle Kennwerte einer Messdatei" })).toHaveAttribute(
    "href",
    "/rechenvorschriften/1.0.0?kennwert=auswertung&gegen=0.9.0",
  );
  await userEvent.selectOptions(screen.getByLabelText("Vergleichen mit"), "");
  await waitFor(() => expect(screen.queryByText("regelguete.py, 0.9.0 → 1.0.0")).toBeNull());
  expect(screen.getByRole("region", { name: "regelguete.py" })).toBeVisible();
});

it("warnt, wenn der installierte Quelltext unter derselben Version anders ist", async () => {
  oeffne("/rechenvorschriften/1.0.0", { ...QUELLE, weicht_ab: true });

  expect(await screen.findByText(/hat aber einen anderen Quelltext/)).toBeVisible();
});

it("sagt, wenn eine ältere Version einen Kennwert noch nicht kennt", async () => {
  oeffne("/rechenvorschriften/1.0.0?kennwert=hauptfrequenz");

  expect(await screen.findByText(/rechnet «hauptfrequenz» noch nicht an einer eigenen Stelle/)).toBeVisible();
});
