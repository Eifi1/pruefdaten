// Beispiele für Tests der Oberfläche: eine Datei, die den ganzen Weg gegangen ist.
import type { Schemas } from "../api/client";

export const LAUF: NonNullable<Schemas["Weg"]["untersuchung"]> = {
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

export const ZEILE: Schemas["Dateizeile"] = {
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
