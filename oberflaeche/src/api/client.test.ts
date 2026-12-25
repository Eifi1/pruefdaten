import { expect, it, vi } from "vitest";

import { fehlantwort, schnittstelle } from "../test/hilfen";
import { adresse, beobachteAbmeldung, Fehlantwort, hole, merkeZugang, sende, setzeErneuern } from "./client";

it("baut die Adresse und lässt leere Angaben weg", () => {
  expect(adresse("/api/dateien", { status: "quarantaene", pruefstand: "", seite: 2, suche: null })).toBe(
    "/api/dateien?status=quarantaene&seite=2",
  );
  expect(adresse("/api/stand")).toBe("/api/stand");
});

it("schickt den Zugang der angemeldeten Person mit", async () => {
  merkeZugang("token-paul");
  const gesehen = schnittstelle({ "GET /api/ich": {} });

  await hole("/api/ich");

  expect(gesehen[0].zugang).toBe("token-paul");
});

it("macht aus einer Fehlantwort einen Fehler mit der Meldung der Schnittstelle", async () => {
  merkeZugang("token-lea");
  schnittstelle({ "POST /api/abgleiche": fehlantwort(403, "Dafür braucht es die Rolle «verwaltung»") });
  const abgemeldet = vi.fn();
  const abbestellen = beobachteAbmeldung(abgemeldet);

  const fehler = await sende("/api/abgleiche").catch((grund: unknown) => grund);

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

  expect(await hole("/api/stand")).toEqual({ gut: true });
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

  await expect(hole("/api/stand")).rejects.toThrow("abgelaufen");

  expect(abgemeldet).toHaveBeenCalledTimes(abmeldungen);
  abbestellen();
});

it("schreibt eine Liste als wiederholten Parameter und lässt Leeres weg", () => {
  expect(adresse("/api/dateien", { status: ["geprueft", "quarantaene"], pruefstand: [], suche: "", seite: 2 })).toBe(
    "/api/dateien?status=geprueft&status=quarantaene&seite=2",
  );
});
