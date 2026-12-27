import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { merkeZugang, type Schemas } from "../api/client";
import { gesperrt, LEA, PAUL, schnittstelle, stelleAuf } from "../test/hilfen";
import { kontakt } from "../teile/kontakt";
import { Stand } from "./Stand";

describe("kontakt", () => {
  const jetzt = new Date("2026-03-04T12:00:00Z");

  it("stuft nach dem Alter des letzten Lebenszeichens ein", () => {
    expect(kontakt("2026-03-04T11:58:00Z", jetzt)).toBe("good");
    expect(kontakt("2026-03-04T11:20:00Z", jetzt)).toBe("attention");
    expect(kontakt("2026-03-04T08:00:00Z", jetzt)).toBe("problem");
    expect(kontakt(null, jetzt)).toBe("inactive");
  });
});

const STAND = {
  zeit: "2026-03-04T12:00:00Z",
  dateien: { geprueft: 10, quarantaene: 1, eingegangen: 2 },
  mit_loeschvermerk: 0,
  rueckstau: 1,
  fehlgeschlagen: [
    {
      datei_id: 9,
      schluessel: "rohdaten/P1/2026/03/04/P1-V001_0003.tdms",
      fehler: "ConnectionError: Speicher nicht erreichbar",
      fehler_am: "2026-03-04T11:50:00Z",
      fehlversuche: 4,
    },
  ],
  messrechner: [
    {
      pruefstand: "P1",
      letzter_kontakt: "2026-03-04T11:59:00Z",
      unlesbar: false,
      laufend: [],
      wartet_auf_hochladen: 1,
      wartend: [
        {
          datei: "P1-V001_0005.tdms",
          fertig_seit: "2026-03-04T10:00:00Z",
          groesse_byte: 5e9,
          fehler: "ValueError: P1-V001_0005.tdms ist grösser als 4 GB",
        },
      ],
      wartet_auf_quittung: 0,
      lokal_vorhanden: 3,
      freier_platz_byte: 880e9,
      aufbewahrung_tage: 14,
      lokal_geloescht: 2,
    },
    {
      pruefstand: "P4",
      letzter_kontakt: null,
      unlesbar: false,
      laufend: [],
      wartet_auf_hochladen: null,
      wartend: [],
      wartet_auf_quittung: null,
      lokal_vorhanden: null,
      freier_platz_byte: null,
      aufbewahrung_tage: null,
      lokal_geloescht: 0,
    },
  ],
  liegen_geblieben: [
    {
      pruefstand: "P1",
      datei: "P1-V001_0004.tdms.tmp",
      groesse_byte: 480000,
      letzte_aenderung: "2026-03-02T09:00:00Z",
      gemeldet_am: "2026-03-03T09:05:00Z",
      entscheid: null,
      entschieden_von: null,
      entschieden_am: null,
    },
  ],
  meldungen: [
    {
      art: "fehlgeschlagen",
      zustaendig: "verwaltung",
      text: "P1-V001_0003.tdms: ConnectionError: Speicher nicht erreichbar",
      verweis: "/dateien/9",
      seit: "2026-03-04T11:50:00Z",
    },
    {
      art: "liegen_geblieben",
      zustaendig: "pruefen",
      text: "P1: P1-V001_0004.tdms.tmp ist liegen geblieben, übergeben oder verwerfen?",
      verweis: "/",
      seit: "2026-03-03T09:05:00Z",
    },
  ],
  letzter_abgleich: {
    id: 3,
    zeit: "2026-03-04T11:45:00Z",
    wer: "steuerung",
    nachverbucht: 1,
    nachquittiert: 0,
    fehlt_im_speicher: 0,
    wieder_da: 0,
    alte_lebenszeichen: 2880,
    schluessel: {},
  },
  belegt_byte: 10_400_000,
  installierte_version: "1.1.0",
  version_freigegeben: false,
  nicht_nachgerechnet: 0,
  profillaeufe: [
    {
      versuch_id: 1,
      versuch: "P1-V001",
      pruefstand: "P1",
      zustand: "stockt",
      seit: "2026-03-04T11:30:00Z",
      lastzyklen: 7,
      letzter_lastzyklus: 7,
      lastzyklen_geplant: 20,
      erster_start: "2026-03-04T09:00:00Z",
      letzter_start: "2026-03-04T11:20:00Z",
      takt_s: 1200,
      voraussichtliches_ende: "2026-03-04T15:40:00Z",
      laufend: {
        datei: "P1-V001_0008.tdms.tmp",
        groesse_byte: 400e3,
        geaendert: "2026-03-04T11:30:00Z",
        anteil: 0.4,
        regelguete: [{ regelkreis: "kraft", r2: 0.89, abweichung_anteil: 0.34, werte: 8000 }],
        verletzt: "kraft: R² 0.8900 unter 0.9950",
      },
      ueberschreitungen: 1,
      juengste_ueberschreitungen: [],
      grenzen: [{ regelkreis: "kraft", r2_mindestens: 0.995, abweichung_hoechstens: 0.1, eigen: false }],
    },
  ],
  weg: {
    im_speicher: 13,
    mehrere_fassungen: 1,
    quittiert: 13,
    erkannt: 12,
    messprogramme: 2,
    gerechnet: 10,
    in_untersuchung: 1,
    sichtbar: 0,
    freigegeben_seit: null,
    abgeholt: 9,
    lokal_geloescht: 2,
  },
} satisfies Schemas["Stand"];

it("zeigt, wo jemand hinsehen muss", async () => {
  merkeZugang("lesen-nur-lokal-0000");
  schnittstelle({ "GET /api/ich": LEA, "GET /api/stand": STAND });

  stelleAuf(<Stand />);

  expect(await screen.findByText(/Rechenvorschrift 1.1.0 ist nicht freigegeben/)).toBeVisible();
  const weg = screen.getByRole("list", { name: "Weg der Messdateien" });
  expect(within(weg).getByRole("link", { name: "1 in Quarantäne" })).toHaveAttribute(
    "href",
    "/dateien?status=quarantaene",
  );
  expect(within(weg).getByText("9 von 13")).toBeVisible();
  const profil = screen.getByRole("region", { name: "Profillauf P1-V001" });
  expect(within(profil).getByText("stockt")).toBeVisible();
  expect(within(profil).getByText("Lastzyklus 7 von 20")).toBeVisible();
  expect(within(profil).getByText("P1-V001_0008.tdms.tmp wird geschrieben")).toBeVisible();
  expect(within(profil).getByText("zuletzt geschrieben vor 30 min")).toBeVisible();
  expect(within(profil).getByText(/Regelgüte bisher, kraft: R² 0.89/)).toBeVisible();
  expect(within(profil).getByText(/reisst die Grenze: kraft: R² 0.8900 unter 0.9950/)).toBeVisible();
  const fehler = screen.getByRole("table", { name: "Dateien mit technischem Fehler" });
  expect(within(fehler).getByRole("link", { name: "P1-V001_0003.tdms" })).toHaveAttribute("href", "/dateien/9");
  const liegen = screen.getByRole("table", { name: "Liegen gebliebene vorläufige Dateien" });
  expect(within(liegen).getByText("P1-V001_0004.tdms.tmp")).toBeVisible();
  const rechner = screen.getByRole("table", { name: "Stand der Messrechner" });
  expect(within(rechner).getByText("vor 60 s")).toBeVisible();
  expect(within(rechner).getByText("nie")).toBeVisible();
  expect(within(rechner).getByText("880 GB")).toBeVisible();
  const wartend = screen.getByRole("table", { name: "Fertige Dateien, die nicht hochgehen" });
  expect(within(wartend).getByText(/grösser als 4 GB/)).toBeVisible();
  expect(screen.getByText(/durch steuerung/)).toHaveTextContent("1 nachverbucht");
  expect(screen.getByText(/durch steuerung/)).toHaveTextContent(/2.880 alte Lebenszeichen gelöscht \(älter als eine Stunde\)/);
  // Lesen darf den Abgleich nicht auslösen
  expect(gesperrt(screen.getByRole("button", { name: /Jetzt abgleichen/ }))).toBe(true);
});

it("stellt die Meldungen der eigenen Rolle nach oben", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  schnittstelle({ "GET /api/ich": PAUL, "GET /api/stand": STAND });

  stelleAuf(<Stand />);

  const meldungen = await screen.findByRole("table", { name: "Offene Meldungen" });
  await waitFor(() => {
    const zeilen = within(meldungen).getAllByRole("row").slice(1);
    expect(zeilen[0]).toHaveTextContent("Prüfen");
    expect(zeilen[1]).toHaveTextContent("Verwaltung");
  });
});

it("lässt die Rolle pruefen über eine liegen gebliebene Messung entscheiden", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const gesehen = schnittstelle({
    "GET /api/ich": PAUL,
    "GET /api/stand": STAND,
    "POST /api/liegen-geblieben/entscheid": [],
  });

  stelleAuf(<Stand />);

  const tabelle = await screen.findByRole("table", { name: "Liegen gebliebene vorläufige Dateien" });
  const knopf = () => within(tabelle).getByRole("button", { name: /Als abgebrochen übergeben/ });
  await waitFor(() => expect(gesperrt(knopf())).toBe(false));
  await userEvent.click(knopf());

  await waitFor(() => expect(gesehen.some((a) => a.art === "POST")).toBe(true));
  expect(gesehen.find((a) => a.art === "POST")?.inhalt).toEqual({
    pruefstand: "P1",
    datei: "P1-V001_0004.tdms.tmp",
    letzte_aenderung: "2026-03-02T09:00:00Z",
    entscheid: "uebergeben",
  });
});

it("zeigt einen gefällten Entscheid, bis der Messrechner ihn ausgeführt hat", async () => {
  merkeZugang("pruefen-nur-lokal-00");
  const entschieden = {
    ...STAND,
    liegen_geblieben: [
      { ...STAND.liegen_geblieben[0], entscheid: "verwerfen", entschieden_von: "Paul Prüfer" },
    ],
  };
  schnittstelle({ "GET /api/ich": PAUL, "GET /api/stand": entschieden });

  stelleAuf(<Stand />);

  const tabelle = await screen.findByRole("table", { name: "Liegen gebliebene vorläufige Dateien" });
  expect(within(tabelle).getByText(/verwerfen, entschieden von Paul Prüfer/)).toBeVisible();
  expect(within(tabelle).queryByRole("button")).toBeNull();
});
