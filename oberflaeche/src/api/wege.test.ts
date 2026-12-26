import { expect, it } from "vitest";

import { adresse, anfrage, lesen } from "./wege";

it("setzt die Angaben in den Weg ein und maskiert sie", () => {
  const freigabe = anfrage("post", "/api/rechenvorschriften/{version}/freigabe", {
    pfad: { version: "1.2.0/x" },
    inhalt: { bemerkung: null },
  });
  expect(freigabe).toEqual({
    art: "post",
    weg: "/api/rechenvorschriften/1.2.0%2Fx/freigabe",
    suche: {},
    inhalt: { bemerkung: null },
  });
  const grenze = { versuch_id: 3, regelkreis: "kraft" };
  expect(anfrage("delete", "/api/versuche/{versuch_id}/grenzen/{regelkreis}", { pfad: grenze }).weg).toBe(
    "/api/versuche/3/grenzen/kraft",
  );
});

it("hängt die Suche an die Adresse", () => {
  const kollektiv = lesen("/api/versuche/{versuch_id}/kollektiv", {
    pfad: { versuch_id: 3 },
    suche: { signal: "kraft_ist" },
  });
  expect(adresse(kollektiv)).toBe("/api/versuche/3/kollektiv?signal=kraft_ist");
});

it("nimmt nur an, was die Beschreibung der Schnittstelle kennt", () => {
  // Diese Zeilen prüft der Typprüfer: Ohne Fehler an der Stelle meldet er die Anmerkung selbst
  // @ts-expect-error Diesen Weg gibt es nicht
  lesen("/api/gibt-es-nicht");
  // @ts-expect-error Der Weg braucht die Nummer der Datei
  lesen("/api/dateien/{datei_id}");
  // @ts-expect-error Den Stand kann man nur lesen
  anfrage("post", "/api/stand");
  // @ts-expect-error Zum Entscheid gehört, für welchen Stand der Datei er gilt
  anfrage("post", "/api/liegen-geblieben/entscheid", { inhalt: { pruefstand: "P1", datei: "a", entscheid: "verwerfen" } });
});
