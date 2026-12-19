import { describe, expect, test } from "vitest";

import type { Schemas } from "../api/client";
import { kurz, wegDerDatei, type Schritt } from "./weg";

// Zeiten ohne Zone gelten als Ortszeit: So hängt der Test nicht an der Zone des Rechners.
const JETZT = new Date("2026-12-19T10:00:00");

const LAUF: NonNullable<Schemas["Weg"]["untersuchung"]> = {
  fassung: 1,
  version: "1.0.0",
  begonnen_am: "2026-12-13T01:56:50",
  geladen_am: "2026-12-13T01:56:51",
  erkannt_am: "2026-12-13T01:56:58",
  vereinheitlicht_am: "2026-12-13T01:56:59",
  gerechnet_am: "2026-12-13T01:57:00",
  beendet_am: "2026-12-13T01:57:01",
  ergebnis: "geprueft",
  schritt: null,
  grund: null,
};

const ZEILE: Schemas["Dateizeile"] = {
  id: 1,
  schluessel: "rohdaten/P1/2026/03/04/P1-V001_0001.tdms",
  name: "P1-V001_0001.tdms",
  pruefstand: "P1",
  versuch_id: 1,
  versuch: "P1-V001",
  lastzyklus: 1,
  startzeit: "2026-03-04T09:00:00",
  status: "geprueft",
  quarantaene_grund: null,
  fehler: null,
  geloescht: false,
  eingegangen_am: "2026-12-13T01:56:41",
  fassungen: 1,
  groesse_byte: 939_000,
  weg: {
    quittiert_am: "2026-12-13T01:56:41.500",
    gerechnet_am: "2026-12-13T01:57:01",
    gerechnet_mit: "1.0.0",
    sichtbar_seit: "2026-12-13T01:57:55",
    freigegeben_mit: "1.0.0",
    freigegeben_von: "Frieda",
    fertig_am: "2026-12-13T01:56:00",
    untersuchung: LAUF,
    abgeholt_am: "2026-12-13T01:57:30",
    lokal_geloescht_am: null,
    lokal_geloescht_grund: null,
    letzter_kontakt: "2026-12-19T09:59:00",
    aufbewahrung_tage: 14,
  },
};

function detail(zeile: Schemas["Dateizeile"]): Schemas["Dateidetail"] {
  return {
    ...zeile,
    messprogramm: "RigControl",
    fehler_am: null,
    fehlversuche: 0,
    geloescht_am: null,
    zurueckholbar: false,
    versuch_daten: null,
    fassungen_liste: [
      {
        nummer: 1,
        sha256: "7e95",
        groesse_byte: 939_000,
        eingegangen_am: "2026-12-13T01:56:41",
        fertig_am: "2026-12-13T01:56:00",
        hochgeladen_am: "2026-12-13T01:56:40",
        abgeholt_am: "2026-12-13T01:57:30",
        lokal_geloescht_am: null,
        speicher_fassung: "a",
        gueltig: true,
        quittiert: true,
        vorschau: true,
        versionen: ["1.0.0"],
      },
    ],
    ereignisse: [],
    untersuchungen: [],
  };
}

const mitLauf = (zeile: Schemas["Dateizeile"], lauf: Partial<typeof LAUF> | null) => ({
  ...zeile,
  weg: { ...zeile.weg, untersuchung: lauf && { ...LAUF, ...lauf } },
});

const zustaende = (schritte: Schritt[]) => schritte.map((s) => s.state);
const schritt = (schritte: Schritt[], key: Schritt["key"]) => schritte.find((s) => s.key === key)!;

describe("eine geprüfte, freigegebene Datei", () => {
  test("ist bis zur Quittung durch, gelöscht wird nach der Frist", () => {
    const schritte = wegDerDatei(detail(ZEILE), undefined, JETZT);

    expect(zustaende(schritte)).toEqual([...Array(8).fill("done"), "pending"]);
    expect(schritt(schritte, "quittung")).toMatchObject({ time: "01:57:30", detail: "von P1" });
    expect(schritt(schritte, "geloescht")).toMatchObject({
      time: "ab 27.12.26",
      detail: "Nach 14 Tagen Aufbewahrung",
    });
    expect(kurz(ZEILE, schritte)).toBe("liegt noch auf dem Messrechner");
  });

  test("ist ganz durch, wenn der Messrechner sie gelöscht hat", () => {
    const zeile = {
      ...ZEILE,
      weg: { ...ZEILE.weg, lokal_geloescht_am: "2026-12-14T08:00:00", lokal_geloescht_grund: "platzmangel" },
    };
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(zustaende(schritte)).toEqual(Array(9).fill("done"));
    expect(schritt(schritte, "geloescht")).toMatchObject({
      time: "14.12. 08:00:00",
      detail: "Vor der Frist, weil der Platz knapp wurde",
    });
    expect(kurz(zeile, schritte)).toBe("abgeschlossen");
  });

  test("trägt auf ihrer Seite Zeiten, am selben Tag nur die Uhrzeit", () => {
    const schritte = wegDerDatei(detail(ZEILE), undefined, JETZT);

    expect(schritte.map((s) => s.time).slice(0, 7)).toEqual([
      "04.03. 09:00:00",
      "13.12. 01:56:40",
      "01:56:41",
      "01:56:58",
      "01:56:59",
      "01:57:00",
      "01:57:55",
    ]);
    expect(schritt(schritte, "gemessen").detail).toBe("P1, Lastzyklus 1");
    expect(schritt(schritte, "erkannt").detail).toBe("RigControl");
    expect(schritt(schritte, "freigegeben").detail).toBe("Version 1.0.0, Frieda");
  });

  test("nennt, wie lange sie nach der Messung auf das Hochladen wartete", () => {
    expect(schritt(wegDerDatei(detail(ZEILE), undefined, JETZT), "hochgeladen").detail).toBe("939 kB");

    const spaet = { ...ZEILE, weg: { ...ZEILE.weg, fertig_am: "2026-12-12T23:56:40" } };
    expect(schritt(wegDerDatei(detail(spaet), undefined, JETZT), "hochgeladen").detail).toBe(
      "939 kB, 2 h nach Messende",
    );
  });

  test("fällt in der Liste auf, wenn sie im Speicher fehlt", () => {
    const zeile = { ...ZEILE, geloescht: true };

    expect(kurz(zeile, wegDerDatei(zeile, undefined, JETZT))).toBe("fehlt im Speicher");
  });

  test("in der Liste ohne Zeiten und Angaben", () => {
    const schritte = wegDerDatei(ZEILE, undefined, JETZT);

    expect(schritte.every((s) => s.time === undefined && s.detail === undefined)).toBe(true);
  });

  test("wartet auf Freigabe, solange ihre Version nicht freigegeben ist", () => {
    const zeile = { ...ZEILE, weg: { ...ZEILE.weg, sichtbar_seit: null, freigegeben_mit: null } };
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(schritt(schritte, "freigegeben")).toMatchObject({
      state: "pending",
      detail: "Version 1.0.0 ist noch nicht freigegeben",
    });
    expect(kurz(zeile, schritte)).toBe("wartet auf Freigabe");
  });
});

describe("die Quittung, solange der Messrechner das Abholen nicht berichtet hat", () => {
  const mitKontakt = (letzter_kontakt: string | null) => ({
    ...ZEILE,
    weg: { ...ZEILE.weg, abgeholt_am: null, letzter_kontakt },
  });

  test("gilt nicht als abgeholt, nur weil er sich gemeldet hat", () => {
    expect(schritt(wegDerDatei(mitKontakt("2026-12-19T09:59:00"), undefined, JETZT), "quittung").state).toBe(
      "pending",
    );
  });

  test("ist offen mit Problem, wenn der Messrechner schweigt", () => {
    const zeile = mitKontakt("2026-12-13T01:00:00");
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(schritt(schritte, "quittung")).toMatchObject({
      state: "warning",
      detail: "P1 meldet sich seit 13.12.26 nicht",
    });
    expect(kurz(zeile, schritte)).toBe("Quittung nicht abgeholt");
  });

  test("ist offen mit Problem, wenn sich der Messrechner nie gemeldet hat", () => {
    expect(schritt(wegDerDatei(mitKontakt(null), undefined, JETZT), "quittung").state).toBe("warning");
  });

  test("ist einfach offen, solange der Messrechner sich meldet", () => {
    const zeile = mitKontakt("2026-12-19T09:59:00");
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(schritt(schritte, "quittung")).toMatchObject({
      state: "pending",
      detail: "Beim nächsten Durchlauf von P1",
    });
    expect(schritt(schritte, "geloescht").detail).toBe("Erst nach der Abholung der Quittung");
    expect(kurz(zeile, schritte)).toBe("Quittung noch nicht abgeholt");
  });
});

describe("eine Datei, die nicht durchkommt", () => {
  test("hält beim Erkennen an, wenn sie keinem Versuch zuzuordnen ist", () => {
    const zeile = {
      ...ZEILE,
      versuch_id: null,
      versuch: null,
      status: "quarantaene",
      quarantaene_grund: "Keine Regel passt auf die Datei (Gruppen: Log)",
      weg: {
        ...ZEILE.weg,
        gerechnet_am: null,
        gerechnet_mit: null,
        sichtbar_seit: null,
        untersuchung: null, // eine Datei von früher, ohne Lauf: die Zeit kommt aus dem Verlauf
      },
    };
    const d = {
      ...detail(zeile),
      ereignisse: [
        { zeit: "2026-12-13T01:57:51", status_alt: "eingegangen", status_neu: "quarantaene", grund: null, wer: null },
      ],
    };
    const schritte = wegDerDatei(d, undefined, JETZT);

    expect(zustaende(schritte).slice(3, 7)).toEqual(["halted", "skipped", "skipped", "skipped"]);
    expect(schritt(schritte, "erkannt")).toMatchObject({
      time: "01:57:51",
      detail: "Keine Regel passt auf die Datei (Gruppen: Log)",
    });
    expect(schritt(schritte, "gerechnet").time).toBe("nicht erreicht");
    // Die Datei liegt sicher im Speicher: Der Rückweg läuft trotzdem
    expect(schritt(schritte, "quittung").state).toBe("done");
    expect(kurz(zeile, schritte)).toBe("angehalten beim Erkennen");
  });

  test("hält ohne Lauf beim Vereinheitlichen an, wenn sie schon zugeordnet war", () => {
    const zeile = mitLauf(
      { ...ZEILE, status: "quarantaene", quarantaene_grund: "Der Zeitkanal läuft nicht vorwärts" },
      null,
    );
    const schritte = wegDerDatei(zeile, undefined, JETZT);

    expect(zustaende(schritte).slice(3, 6)).toEqual(["done", "halted", "skipped"]);
    expect(kurz(zeile, schritte)).toBe("angehalten beim Vereinheitlichen");
  });

  test("hält dort an, wo der Lauf anhielt, auch beim Rechnen", () => {
    const zeile = mitLauf(
      { ...ZEILE, status: "quarantaene", quarantaene_grund: "Keines der Signale steht im Verzeichnis" },
      { ergebnis: "quarantaene", schritt: "rechnen", gerechnet_am: null },
    );
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(zustaende(schritte).slice(3, 7)).toEqual(["done", "done", "halted", "skipped"]);
    expect(schritt(schritte, "vereinheitlicht").time).toBe("01:56:59");
    expect(schritt(schritte, "gerechnet")).toMatchObject({
      time: "01:57:01",
      detail: "Keines der Signale steht im Verzeichnis",
    });
  });

  test("wartet auf die Steuerung", () => {
    const zeile = mitLauf({ ...ZEILE, status: "eingegangen", weg: { ...ZEILE.weg, sichtbar_seit: null } }, null);
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(zustaende(schritte).slice(3, 7)).toEqual(["pending", "pending", "pending", "pending"]);
    expect(schritt(schritte, "erkannt")).toMatchObject({ time: "wartet", detail: "Auf die Steuerung" });
    expect(kurz(zeile, schritte)).toBe("wartet auf Untersuchung");
  });

  test("wird gerade untersucht", () => {
    const zeile = mitLauf(
      { ...ZEILE, status: "eingegangen", weg: { ...ZEILE.weg, sichtbar_seit: null } },
      { begonnen_am: "2026-12-19T09:59:50", beendet_am: null, ergebnis: null },
    );
    const schritte = wegDerDatei(zeile, undefined, JETZT);

    expect(zustaende(schritte).slice(3, 7)).toEqual(["active", "pending", "pending", "pending"]);
    expect(kurz(zeile, schritte)).toBe("wird untersucht");
  });

  test("hängt, wenn ein Lauf eine halbe Stunde ohne Ende ist", () => {
    const zeile = mitLauf(
      { ...ZEILE, status: "eingegangen" },
      { begonnen_am: "2026-12-19T09:00:00", beendet_am: null, ergebnis: null },
    );

    expect(schritt(wegDerDatei(detail(zeile), undefined, JETZT), "erkannt")).toMatchObject({
      state: "warning",
      detail: "Die Untersuchung hängt, sie endete nie",
    });
  });

  test("hatte einen technischen Fehler beim Laden", () => {
    const zeile = mitLauf(
      { ...ZEILE, status: "eingegangen", fehler: "ConnectionError: Speicher nicht erreichbar" },
      { ergebnis: "fehler", schritt: "laden", erkannt_am: null, vereinheitlicht_am: null, gerechnet_am: null },
    );
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(schritt(schritte, "erkannt")).toMatchObject({
      state: "warning",
      detail: "Laden aus dem Speicher scheiterte, wird wiederholt",
    });
    expect(kurz(zeile, schritte)).toBe("Fehler bei der Untersuchung");
  });

  test("ist abgebrochen gemessen: keine Kennwerte, aber kein Halt", () => {
    const zeile = { ...ZEILE, status: "abgebrochen", weg: { ...ZEILE.weg, gerechnet_am: null, sichtbar_seit: null } };
    const schritte = wegDerDatei(detail(zeile), undefined, JETZT);

    expect(zustaende(schritte).slice(3, 7)).toEqual(["done", "skipped", "skipped", "skipped"]);
    expect(schritt(schritte, "gerechnet").time).toBe("entfällt");
    expect(kurz(zeile, schritte)).toBe("Messung abgebrochen");
  });
});
