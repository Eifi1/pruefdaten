import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import { Anwendung } from "./Anwendung";
import { kennwort } from "./api/client";
import { fehlantwort, LEA, PAUL, schnittstelle, stelleAuf } from "./test/hilfen";

const PERSONEN = [
  { ...LEA, kennwort: "kennwort-lea" },
  { ...PAUL, kennwort: "kennwort-paul" },
];
const ICH = (a: { kennwort: string | null }) => (a.kennwort === "kennwort-lea" ? LEA : PAUL);

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

it("beginnt in der lokalen Entwicklung angemeldet und wechselt die Person ohne Anmeldung", async () => {
  schnittstelle({ "GET /api/entwicklung/personen": PERSONEN, "GET /api/ich": ICH });
  stelleAuf(<Anwendung />);

  const menue = await screen.findByRole("button", { name: /Paul Prüfer/ }, { timeout: 5000 });
  expect(kennwort()).toBe("kennwort-paul");
  await userEvent.click(menue);
  await userEvent.click(await screen.findByRole("menuitemradio", { name: "Lea · nur lesen" }));

  await waitFor(() => expect(kennwort()).toBe("kennwort-lea"));
  expect(await screen.findByRole("button", { name: /Lea Lesen/ })).toBeVisible();
});

it("zeigt nach dem Abmelden die Anmeldung, mit den Personen zur Auswahl", async () => {
  schnittstelle({ "GET /api/entwicklung/personen": PERSONEN, "GET /api/ich": ICH });
  stelleAuf(<Anwendung />);

  await userEvent.click(await screen.findByRole("button", { name: "Abmelden" }));
  expect(await screen.findByLabelText("Kennwort")).toBeVisible();
  await userEvent.click(await screen.findByRole("button", { name: "Lea Lesen · nur lesen" }));

  expect(await screen.findByRole("button", { name: "Abmelden" })).toBeVisible();
  expect(kennwort()).toBe("kennwort-lea");
});

it("verlangt ohne den Weg der Entwicklung wie bisher das Kennwort", async () => {
  schnittstelle({ "GET /api/entwicklung/personen": fehlantwort(404, "Not Found") });
  stelleAuf(<Anwendung />);

  expect(await screen.findByLabelText("Kennwort")).toBeVisible();
  expect(screen.queryByText(/Lokale Entwicklung, ohne Kennwort/)).toBeNull();
  expect(kennwort()).toBeNull();
});
