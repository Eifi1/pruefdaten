// Der Weg aller Messdateien auf «Stand»: je Station, wie viele angekommen sind, und was dort
// hängt. Dieselben Schritte wie beim Weg einer einzelnen Datei, ohne «Vereinheitlicht», das
// mit dem Erkennen zusammen geschieht und keine eigene Zahl hat.
import type { ProcessStepState } from "@eifi1/ui-kit";

import type { Schemas } from "../api/client";
import { ganz, groesse, tag } from "../format";
import { OHNE_KONTAKT_MS } from "./weg";

type Stand = Schemas["Stand"];

/** Eine Station. Hinweise mit Verweis führen in die gefilterte Liste. */
export interface Station {
  key: string;
  label: string;
  state: ProcessStepState;
  time: string;
  hinweise: { text: string; verweis?: string }[];
}

function anzahl(n: number, eins: string, mehr: string): string {
  return `${ganz(n)} ${n === 1 ? eins : mehr}`;
}

export function stationen(s: Stand): Station[] {
  const w = s.weg;
  const jetzt = new Date(s.zeit).getTime();
  const schweigen = s.messrechner.filter(
    (m) => !m.letzter_kontakt || jetzt - new Date(m.letzter_kontakt).getTime() > OHNE_KONTAKT_MS,
  ).length;
  const gehenNichtHoch = s.messrechner.reduce((summe, m) => summe + (m.wartet_auf_hochladen ?? 0), 0);
  const quarantaene = s.dateien.quarantaene ?? 0;
  const fehler = s.fehlgeschlagen.length;
  const ohneQuittung = w.im_speicher - w.quittiert;
  const nichtAbgeholt = w.quittiert - w.abgeholt;

  return [
    {
      key: "messrechner",
      label: "Messrechner",
      state: s.messrechner.length === 0 ? "pending" : schweigen || gehenNichtHoch ? "warning" : "done",
      time: anzahl(s.messrechner.length, "Prüfstand", "Prüfstände"),
      hinweise: [
        schweigen ? { text: `${ganz(schweigen)} ohne Kontakt` } : { text: "alle in Kontakt" },
        ...(gehenNichtHoch ? [{ text: anzahl(gehenNichtHoch, "Datei geht nicht hoch", "Dateien gehen nicht hoch") }] : []),
      ],
    },
    {
      key: "hochgeladen",
      label: "Hochgeladen",
      state: s.mit_loeschvermerk ? "warning" : w.im_speicher ? "done" : "pending",
      time: anzahl(w.im_speicher, "Datei", "Dateien"),
      hinweise: [
        { text: groesse(s.belegt_byte) },
        ...(w.mehrere_fassungen
          ? [{ text: `${ganz(w.mehrere_fassungen)} nachgeliefert` }]
          : []),
        ...(s.mit_loeschvermerk
          ? [{ text: `${ganz(s.mit_loeschvermerk)} fehlen im Speicher`, verweis: "/dateien?status=geloescht" }]
          : []),
      ],
    },
    {
      key: "verbucht",
      label: "Verbucht",
      state: ohneQuittung > 0 ? "warning" : w.im_speicher ? "done" : "pending",
      time: anzahl(w.im_speicher, "Datei", "Dateien"),
      hinweise: [
        ohneQuittung > 0 ? { text: `${ganz(ohneQuittung)} ohne Quittung` } : { text: "alle quittiert" },
      ],
    },
    {
      key: "erkannt",
      label: "Erkannt",
      state: quarantaene ? "warning" : w.erkannt ? "done" : "pending",
      time: anzahl(w.erkannt, "Datei", "Dateien"),
      hinweise: [
        { text: anzahl(w.messprogramme, "Messprogramm", "Messprogramme") },
        ...(quarantaene ? [{ text: `${ganz(quarantaene)} in Quarantäne`, verweis: "/dateien?status=quarantaene" }] : []),
      ],
    },
    {
      key: "gerechnet",
      label: "Gerechnet",
      state: fehler ? "warning" : s.rueckstau || w.in_untersuchung ? "active" : w.gerechnet ? "done" : "pending",
      time: anzahl(w.gerechnet, "Datei", "Dateien"),
      hinweise: [
        ...(w.in_untersuchung ? [{ text: `${ganz(w.in_untersuchung)} in Untersuchung` }] : []),
        ...(s.rueckstau ? [{ text: `${ganz(s.rueckstau)} warten`, verweis: "/dateien?status=eingegangen" }] : []),
        ...(fehler ? [{ text: `${ganz(fehler)} mit Fehler`, verweis: "/dateien?status=fehlgeschlagen" }] : []),
        ...(!w.in_untersuchung && !s.rueckstau && !fehler ? [{ text: "kein Rückstau" }] : []),
      ],
    },
    {
      key: "freigegeben",
      label: "Freigegeben",
      state: !s.version_freigegeben && w.gerechnet ? "warning" : w.sichtbar ? "done" : "pending",
      time: anzahl(w.sichtbar, "Datei", "Dateien"),
      hinweise: [
        s.version_freigegeben
          ? { text: `Version ${s.installierte_version} seit ${tag(w.freigegeben_seit)}` }
          : { text: `Version ${s.installierte_version} nicht freigegeben`, verweis: "/rechenvorschriften" },
      ],
    },
    {
      key: "quittung",
      label: "Quittung abgeholt",
      state: nichtAbgeholt > 0 ? (schweigen ? "warning" : "pending") : w.abgeholt ? "done" : "pending",
      time: `${ganz(w.abgeholt)} von ${ganz(w.quittiert)}`,
      hinweise: nichtAbgeholt > 0 ? [{ text: `${ganz(nichtAbgeholt)} noch nicht abgeholt` }] : [],
    },
    {
      key: "geloescht",
      label: "Lokal gelöscht",
      state: w.abgeholt > 0 && w.lokal_geloescht === w.abgeholt ? "done" : "pending",
      time: anzahl(w.lokal_geloescht, "Datei", "Dateien"),
      hinweise: [{ text: "nach der Aufbewahrungsfrist" }],
    },
  ];
}
