import { expect, it, vi } from "vitest";

import { fehlantwort, schnittstelle } from "../test/hilfen";
import { adresse, beobachteAbmeldung, Fehlantwort, hole, kennwort, merkeKennwort, sende } from "./client";

it("baut die Adresse und lässt leere Angaben weg", () => {
  expect(adresse("/api/dateien", { status: "quarantaene", pruefstand: "", seite: 2, suche: null })).toBe(
    "/api/dateien?status=quarantaene&seite=2",
  );
  expect(adresse("/api/stand")).toBe("/api/stand");
});

it("schickt das Kennwort der angemeldeten Person mit", async () => {
  merkeKennwort("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({ "GET /api/ich": { name: "Paul", rollen: ["pruefen"] } });

  await hole("/api/ich");

  expect(gesehen[0].kennwort).toBe("pruefen-nur-lokal-00");
});

it("macht aus einer Fehlantwort einen Fehler mit der Meldung der Schnittstelle", async () => {
  merkeKennwort("lesen-nur-lokal-0000");
  schnittstelle({ "POST /api/abgleiche": fehlantwort(403, "Dafür braucht es die Rolle «verwaltung»") });

  const fehler = await sende("/api/abgleiche").catch((grund: unknown) => grund);

  expect(fehler).toBeInstanceOf(Fehlantwort);
  expect((fehler as Fehlantwort).status).toBe(403);
  expect((fehler as Fehlantwort).message).toBe("Dafür braucht es die Rolle «verwaltung»");
  expect(kennwort()).toBe("lesen-nur-lokal-0000"); // verboten heisst nicht abgemeldet
});

it("meldet ab, wenn die Schnittstelle das Kennwort nicht mehr kennt", async () => {
  merkeKennwort("abgelaufen-00000000");
  schnittstelle({ "GET /api/stand": fehlantwort(401, "Nicht angemeldet") });
  const abgemeldet = vi.fn();
  const abbestellen = beobachteAbmeldung(abgemeldet);

  await expect(hole("/api/stand")).rejects.toThrow("Nicht angemeldet");

  expect(kennwort()).toBeNull();
  expect(abgemeldet).toHaveBeenCalledOnce();
  abbestellen();
});

it("lässt bei einem falschen Kennwort an der Anmeldung die Sitzung in Ruhe", async () => {
  merkeKennwort("noch-gueltig-0000000");
  schnittstelle({ "GET /api/ich": fehlantwort(401, "Nicht angemeldet") });

  await expect(hole("/api/ich", undefined, "geraten")).rejects.toThrow("Nicht angemeldet");

  expect(kennwort()).toBe("noch-gueltig-0000000");
});

it("schreibt eine Liste als wiederholten Parameter und lässt Leeres weg", () => {
  expect(adresse("/api/dateien", { status: ["geprueft", "quarantaene"], pruefstand: [], suche: "", seite: 2 })).toBe(
    "/api/dateien?status=geprueft&status=quarantaene&seite=2",
  );
});
