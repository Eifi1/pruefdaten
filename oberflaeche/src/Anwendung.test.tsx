import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { Anwendung } from "./Anwendung";
import { eigenerWeg } from "./api/anmeldung";
import type { Schemas } from "./api/client";
import { fehlantwort, LEA, PAUL, schnittstelle, stelleAuf } from "./test/hilfen";

const LOKAL: Schemas["Anmeldung"] = {
  art: "lokal",
  aussteller: null,
  client: null,
  umfang: null,
  personen: [
    { name: LEA.name, rollen: LEA.rollen, zugang: "token-lea" },
    { name: PAUL.name, rollen: PAUL.rollen, zugang: "token-paul" },
  ],
};
const DIENST: Schemas["Anmeldung"] = {
  art: "oidc",
  aussteller: "https://anmeldung.example.com",
  client: "oberflaeche",
  umfang: "openid profile",
  personen: [],
};
const ICH = (a: { zugang: string | null }) => (a.zugang === "token-lea" ? LEA : PAUL);

/** Der Anmeldedienst: was die Bibliothek nach der Rückkehr und beim Neuladen meldet. */
const dienst = vi.hoisted(() => ({
  getUser: vi.fn(),
  signinRedirect: vi.fn(),
  signinRedirectCallback: vi.fn(),
  signinSilent: vi.fn(),
  signoutRedirect: vi.fn(),
  removeUser: vi.fn(),
  events: { addAccessTokenExpiring: vi.fn() },
}));
vi.mock("oidc-client-ts", () => ({
  UserManager: vi.fn(function () {
    return dienst;
  }),
  WebStorageStateStore: vi.fn(),
}));

beforeEach(() => {
  vi.clearAllMocks();
  dienst.getUser.mockResolvedValue(null);
  dienst.signoutRedirect.mockResolvedValue(undefined);
  dienst.signinRedirect.mockResolvedValue(undefined);
  window.history.replaceState(null, "", "/");
});

const abmelden = () => screen.findByRole("button", { name: "Abmelden" }, { timeout: 5000 });

it("beginnt in der lokalen Entwicklung angemeldet und wechselt die Person ohne Anmeldung", async () => {
  const gesehen = schnittstelle({ "GET /api/anmeldung": LOKAL, "GET /api/ich": ICH, "GET /api/versuche": [] });
  stelleAuf(<Anwendung />);

  await userEvent.click(await screen.findByRole("button", { name: /Rolle: Paul Prüfer|role: Paul Prüfer/i }, { timeout: 5000 }));
  await userEvent.click(await screen.findByRole("menuitemradio", { name: "Lea · nur lesen" }));

  expect(await screen.findByRole("link", { name: "Mein Zugang: Lea Lesen" })).toBeVisible();
  expect(gesehen.filter((a) => a.weg === "/api/ich").at(-1)?.zugang).toBe("token-lea");
  // Ein Seitenwechsel fragt nicht noch einmal, wie man sich anmeldet
  await userEvent.click(screen.getAllByRole("link", { name: "Versuche" })[0]);
  await screen.findByRole("heading", { name: "Versuche" });
  expect(gesehen.filter((a) => a.weg === "/api/anmeldung")).toHaveLength(1);
});

it("zeigt nach dem Abmelden die Personen zur Auswahl", async () => {
  schnittstelle({ "GET /api/anmeldung": LOKAL, "GET /api/ich": ICH });
  stelleAuf(<Anwendung />);

  await userEvent.click(await abmelden());
  await userEvent.click(await screen.findByRole("button", { name: "Lea Lesen · nur lesen" }));

  expect(await screen.findByRole("link", { name: "Mein Zugang: Lea Lesen" })).toBeVisible();
});

it("leitet zum Anmeldedienst weiter und merkt sich, wo man war", async () => {
  schnittstelle({ "GET /api/anmeldung": DIENST });
  window.history.replaceState(null, "", "/versuche/4?x=1");
  stelleAuf(<Anwendung />, "/versuche/4");

  await userEvent.click(await screen.findByRole("button", { name: "Anmelden" }));

  expect(dienst.signinRedirect).toHaveBeenCalledWith({ state: "/versuche/4?x=1" });
});

it("nimmt nach der Rückkehr den Zugang an und meldet beim Dienst wieder ab", async () => {
  const gesehen = schnittstelle({ "GET /api/anmeldung": DIENST, "GET /api/ich": ICH, "GET /api/ich/handlungen": [] });
  dienst.signinRedirectCallback.mockResolvedValue({ access_token: "token-lea", state: "/zugang" });
  window.history.replaceState(null, "", "/anmeldung?code=1&state=2");
  stelleAuf(<Anwendung />, "/anmeldung?code=1&state=2");

  expect(await screen.findByRole("heading", { name: "Mein Zugang" }, { timeout: 5000 })).toBeVisible();
  expect(gesehen.find((a) => a.weg === "/api/ich")?.zugang).toBe("token-lea");
  await userEvent.click(await abmelden());
  expect(dienst.signoutRedirect).toHaveBeenCalledOnce();
});

it("erneuert beim Neuladen einen abgelaufenen Zugang", async () => {
  schnittstelle({ "GET /api/anmeldung": DIENST, "GET /api/ich": ICH });
  dienst.getUser.mockResolvedValue({ expired: true, refresh_token: "r", access_token: "alt" });
  dienst.signinSilent.mockResolvedValue({ access_token: "token-paul" });
  stelleAuf(<Anwendung />);

  expect(await screen.findByRole("link", { name: "Mein Zugang: Paul Prüfer" }, { timeout: 5000 })).toBeVisible();
});

it("sagt, warum die Anmeldung nicht geklappt hat", async () => {
  schnittstelle({ "GET /api/anmeldung": DIENST });
  dienst.signinRedirectCallback.mockRejectedValue(new Error("access_denied"));
  window.history.replaceState(null, "", "/anmeldung?error=access_denied&state=2");
  stelleAuf(<Anwendung />, "/anmeldung?error=access_denied&state=2");

  expect(await screen.findByText(/nicht geklappt: access_denied/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Anmelden" })).toBeVisible();
});

it("erklärt einem Konto ohne Rolle, warum es nichts sieht", async () => {
  const otto = { ...LEA, name: "Otto Ohnegruppe", rollen: [], gruppen: [{ name: "kantine", rolle: null }], aussteller: "x" };
  const gesehen = schnittstelle({ "GET /api/anmeldung": DIENST, "GET /api/ich": otto, "GET /api/ich/handlungen": [] });
  dienst.getUser.mockResolvedValue({ expired: false, access_token: "token-otto" });
  stelleAuf(<Anwendung />, "/versuche");

  expect(await screen.findByText(/Dieses Konto hat hier keinen Zugang/, {}, { timeout: 5000 })).toBeVisible();
  expect(screen.getByRole("cell", { name: "kantine" })).toBeVisible();
  // Weder die Seite noch der Live-Strom fragt etwas, das ohnehin abgelehnt würde
  const wege = new Set(gesehen.map((a) => a.weg).filter((weg) => weg.startsWith("/api/")));
  expect(wege).toEqual(new Set(["/api/anmeldung", "/api/ich", "/api/ich/handlungen"]));
});

it("bietet einen neuen Versuch an, wenn die Schnittstelle nicht antwortet", async () => {
  let antwortet = false;
  schnittstelle({
    "GET /api/anmeldung": () => (antwortet ? LOKAL : fehlantwort(502, "Bad Gateway")),
    "GET /api/ich": ICH,
  });
  stelleAuf(<Anwendung />);

  const nochmals = await screen.findByRole("button", { name: "Noch einmal versuchen" });
  antwortet = true;
  await userEvent.click(nochmals);

  await waitFor(async () => expect(await abmelden()).toBeVisible());
});

it("geht nach der Anmeldung nie auf eine fremde Adresse", () => {
  expect(eigenerWeg("/versuche/4?x=1")).toBe("/versuche/4?x=1");
  for (const fremd of ["//boese.example.com", "/\\boese.example.com", "https://boese.example.com", "/anmeldung?x", null, 3]) {
    expect(eigenerWeg(fremd)).toBe("/");
  }
});
