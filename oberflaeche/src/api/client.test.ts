import { expect, it, vi } from "vitest";

import { fehlantwort, schnittstelle } from "../test/hilfen";
import { beobachteAbmeldung, Fehlantwort, merkeZugang, schicke, setzeErneuern } from "./client";
import { adresse, anfrage, lesen } from "./wege";

it("baut die Adresse und lässt leere Angaben weg", () => {
  expect(adresse({ weg: "/api/dateien", suche: { status: "quarantaene", pruefstand: "", seite: 2, suche: null } })).toBe(
    "/api/dateien?status=quarantaene&seite=2",
  );
  expect(adresse(lesen("/api/stand"))).toBe("/api/stand");
});

it("schickt den Zugang der angemeldeten Person mit", async () => {
  merkeZugang("token-paul");
  const gesehen = schnittstelle({ "GET /api/ich": {} });

  await schicke(lesen("/api/ich"));

  expect(gesehen[0].zugang).toBe("token-paul");
});

it("macht aus einer Fehlantwort einen Fehler mit der Meldung der Schnittstelle", async () => {
  merkeZugang("token-lea");
  schnittstelle({ "POST /api/abgleiche": fehlantwort(403, "Dafür braucht es die Rolle «verwaltung»") });
  const abgemeldet = vi.fn();
  const abbestellen = beobachteAbmeldung(abgemeldet);

  const fehler = await schicke(anfrage("post", "/api/abgleiche")).catch((grund: unknown) => grund);

  expect(abgemeldet).not.toHaveBeenCalled(); // verboten heisst nicht abgemeldet
  abbestellen();

  expect(fehler).toBeInstanceOf(Fehlantwort);
  expect((fehler as Fehlantwort).status).toBe(403);
  expect((fehler as Fehlantwort).message).toBe("Dafür braucht es die Rolle «verwaltung»");
});

/** Antwortet auf einen abgelaufenen Zugang mit 401, auf jeden anderen mit einem Inhalt. */
const ABGELAUFEN = (a: { zugang: string | null }) => (a.zugang === "alt" ? fehlantwort(401, "abgelaufen") : { gut: true });

it("erneuert einen abgelaufenen Zugang und fragt noch einmal", async () => {
  merkeZugang("alt");
  const gesehen = schnittstelle({ "GET /api/stand": ABGELAUFEN });
  setzeErneuern(async () => {
    merkeZugang("neu");
    return "neu";
  });

  expect(await schicke(lesen("/api/stand"))).toEqual({ gut: true });
  expect(gesehen.map((a) => a.zugang)).toEqual(["alt", "neu"]);
});

it.each([
  ["abgelaufen", 1],
  ["gescheitert", 0], // ohne Netz gilt die Anmeldung vielleicht noch
] as const)("meldet nur ab, wenn die Anmeldung vorbei ist: %s", async (stand, abmeldungen) => {
  merkeZugang("alt");
  schnittstelle({ "GET /api/stand": ABGELAUFEN });
  setzeErneuern(async () => stand);
  const abgemeldet = vi.fn();
  const abbestellen = beobachteAbmeldung(abgemeldet);

  await expect(schicke(lesen("/api/stand"))).rejects.toThrow("abgelaufen");

  expect(abgemeldet).toHaveBeenCalledTimes(abmeldungen);
  abbestellen();
});

it("schreibt eine Liste als wiederholten Parameter und lässt Leeres weg", () => {
  expect(adresse({ weg: "/api/dateien", suche: { status: ["geprueft", "quarantaene"], pruefstand: [], suche: "", seite: 2 } })).toBe(
    "/api/dateien?status=geprueft&status=quarantaene&seite=2",
  );
});
