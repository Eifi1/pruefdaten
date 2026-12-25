// Der Weg einer Messdatei in neun Schritten, vom Messen bis zum Löschen auf dem Messrechner.
// Abgeleitet aus dem, was die Schnittstelle zur Datei weiss. Für die Liste reicht die Zeile,
// die Seite der Datei gibt Zeiten und Angaben dazu.
import type { ProcessStep, ProcessStepState } from "@eifi1/ui-kit";

import type { Schemas } from "../api/client";
import { dauer, ganz, groesse, zahl } from "../format";

type Zeile = Schemas["Dateizeile"];
type Detail = Schemas["Dateidetail"];
type Kennwerte = Schemas["KennwerteAus"];

export type SchrittName =
  | "gemessen"
  | "hochgeladen"
  | "verbucht"
  | "erkannt"
  | "vereinheitlicht"
  | "gerechnet"
  | "freigegeben"
  | "quittung"
  | "geloescht";

export interface Schritt extends ProcessStep {
  key: SchrittName;
  time?: string;
  detail?: string;
}

/** So lange darf ein Messrechner schweigen, bis es auffällt. Wie die Meldungen auf «Stand». */
export const OHNE_KONTAKT_MS = 60 * 60 * 1000;

const NAMEN: Record<SchrittName, string> = {
  gemessen: "Gemessen",
  hochgeladen: "Hochgeladen",
  verbucht: "Verbucht",
  erkannt: "Erkannt",
  vereinheitlicht: "Vereinheitlicht",
  gerechnet: "Gerechnet",
  freigegeben: "Freigegeben",
  quittung: "Quittung abgeholt",
  geloescht: "Lokal gelöscht",
};

const TAG = new Intl.DateTimeFormat("de-CH", { day: "2-digit", month: "2-digit" });
const UHR = new Intl.DateTimeFormat("de-CH", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const DATUM = new Intl.DateTimeFormat("de-CH", { dateStyle: "short" });

/** «13.12. 01:56:40», am selben Tag wie der Schritt davor nur «01:56:41», aus einem anderen
 *  Jahr «04.03.25 09:00:00». */
function zeitpunkt(wert: string, vorher: string | undefined, jetzt: Date): string {
  const zeit = new Date(wert);
  const uhr = UHR.format(zeit);
  if (zeit.getFullYear() !== jetzt.getFullYear()) return `${DATUM.format(zeit)} ${uhr}`;
  const tag = TAG.format(zeit);
  return vorher && TAG.format(new Date(vorher)) === tag ? uhr : `${tag} ${uhr}`;
}

/** Ab so langer Wartezeit zwischen Messende und Hochladen nennt der Weg sie. */
export const GEWARTET_AB_MS = 5 * 60 * 1000;

/** «2 h nach Messende», wenn die Datei auffällig lange auf dem Messrechner wartete. */
function gewartet(fertig: string | null, hochgeladen: string | null): string | undefined {
  if (!fertig || !hochgeladen) return undefined;
  const ms = new Date(hochgeladen).getTime() - new Date(fertig).getTime();
  return ms >= GEWARTET_AB_MS ? `${dauer(ms)} nach Messende` : undefined;
}

/** Ein Lauf, der so lange ohne Ende ist, hängt: Sein Prozess ist vermutlich abgestürzt. */
export const HAENGT_MS = 30 * 60 * 1000;

/** Der Schritt des Wegs, in dem die Untersuchung anhielt. Laden gehört zum Erkennen. */
const IM_SCHRITT: Record<string, "erkannt" | "vereinheitlicht" | "gerechnet" | undefined> = {
  laden: "erkannt",
  erkennen: "erkannt",
  vereinheitlichen: "vereinheitlicht",
  rechnen: "gerechnet",
  schreiben: "gerechnet",
};

/** Die drei Zustände der Untersuchung, wenn sie in diesem Schritt so endete. */
function ab(
  wo: "erkannt" | "vereinheitlicht" | "gerechnet",
  dort: ProcessStepState,
  danach: ProcessStepState,
): [ProcessStepState, ProcessStepState, ProcessStepState] {
  const stelle = ["erkannt", "vereinheitlicht", "gerechnet"].indexOf(wo);
  return [0, 1, 2].map((i) => (i < stelle ? "done" : i === stelle ? dort : danach)) as [
    ProcessStepState,
    ProcessStepState,
    ProcessStepState,
  ];
}

const GRUND: Record<string, string | undefined> = {
  frist: "Nach der Aufbewahrungsfrist",
  platzmangel: "Vor der Frist, weil der Platz knapp wurde",
};

/** Ab wann eine abgeholte Datei lokal gelöscht werden darf. */
function frist(abgeholt: string, tage: number): string {
  return DATUM.format(new Date(new Date(abgeholt).getTime() + tage * 86_400_000));
}

/** Die Zeit, zu der eine Datei zuletzt in einen Status kam, aus ihrem Verlauf. */
function seit(d: Detail | undefined, status: string): string | undefined {
  return d?.ereignisse.findLast((e) => e.status_neu === status)?.zeit;
}

function istDetail(z: Zeile | Detail): z is Detail {
  return "fassungen_liste" in z;
}

/** Die Schritte einer Datei. Mit Detail und Kennwerten tragen sie Zeiten und Angaben. */
export function wegDerDatei(z: Zeile | Detail, kennwerte?: Kennwerte, jetzt: Date = new Date()): Schritt[] {
  const d = istDetail(z) ? z : undefined;
  const fassung = d?.fassungen_liste.find((f) => f.gueltig);
  const w = z.weg;
  const k = kennwerte && fassung && kennwerte.herkunft.fassung === fassung.nummer ? kennwerte : undefined;
  const erkannt = z.versuch_id !== null;

  // Erkennen, Vereinheitlichen und Rechnen laufen in einem Zug. Der jüngste Lauf für die
  // gültige Fassung sagt, wann jeder Schritt fertig war und wo er anhielt.
  const u = w.untersuchung;
  const zeitDes: Partial<Record<SchrittName, string>> = {
    erkannt: u?.erkannt_am ?? undefined,
    vereinheitlicht: u?.vereinheitlicht_am ?? undefined,
    gerechnet: u?.gerechnet_am ?? w.gerechnet_am ?? undefined,
  };
  let untersuchung: [ProcessStepState, ProcessStepState, ProcessStepState];
  let anhalten: Partial<Record<SchrittName, { time?: string; detail?: string }>> = {};
  const laeuft = u !== null && u.beendet_am === null;
  if (z.status === "geprueft") {
    untersuchung = ["done", "done", "done"];
  } else if (z.status === "quarantaene") {
    // Ohne Lauf (Dateien von früher) bleibt die alte Schätzung: zugeordnet heisst erkannt
    const wo = (u?.schritt && IM_SCHRITT[u.schritt]) || (erkannt ? "vereinheitlicht" : "erkannt");
    untersuchung = ab(wo, "halted", "skipped");
    anhalten = {
      [wo]: { time: u?.beendet_am ?? seit(d, "quarantaene"), detail: z.quarantaene_grund ?? undefined },
    };
  } else if (z.status === "abgebrochen") {
    untersuchung = erkannt ? ["done", "skipped", "skipped"] : ["halted", "skipped", "skipped"];
    if (!erkannt) anhalten = { erkannt: { time: seit(d, "abgebrochen"), detail: "Nicht zuzuordnen" } };
  } else if (laeuft && jetzt.getTime() - new Date(u.begonnen_am).getTime() > HAENGT_MS) {
    untersuchung = ["warning", "pending", "pending"];
    anhalten = { erkannt: { time: u.begonnen_am, detail: "Die Untersuchung hängt, sie endete nie" } };
  } else if (laeuft) {
    untersuchung = ["active", "pending", "pending"];
    anhalten = { erkannt: { time: u.begonnen_am, detail: "Wird gerade untersucht" } };
  } else if (z.fehler) {
    const wo = (u?.ergebnis === "fehler" && u.schritt && IM_SCHRITT[u.schritt]) || "erkannt";
    untersuchung = ab(wo, "warning", "pending");
    anhalten = {
      [wo]: {
        time: u?.beendet_am ?? d?.fehler_am ?? undefined,
        detail: u?.schritt === "laden" ? "Laden aus dem Speicher scheiterte, wird wiederholt" : "Technischer Fehler, wird wiederholt",
      },
    };
  } else {
    untersuchung = ["pending", "pending", "pending"];
    anhalten = { erkannt: { time: "wartet", detail: "Auf die Steuerung" } };
  }
  const [zErkannt, zVereinheitlicht, zGerechnet] = untersuchung;
  const entfaellt = z.status === "abgebrochen" ? "entfällt" : "nicht erreicht";

  const quittungDa = w.quittiert_am !== null;
  // Abholen und Löschen berichtet der Übergabedienst. Schweigt er, fällt das auf.
  const abgeholt = w.abgeholt_am !== null;
  const schweigt =
    w.letzter_kontakt === null || jetzt.getTime() - new Date(w.letzter_kontakt).getTime() > OHNE_KONTAKT_MS;

  const schritte: Omit<Schritt, "label">[] = [
    {
      key: "gemessen",
      state: "done",
      time: z.startzeit ?? "Zeit unbekannt",
      detail: [
        z.pruefstand,
        z.lastzyklus !== null ? `Lastzyklus ${ganz(z.lastzyklus)}` : undefined,
        z.status === "abgebrochen" ? "abgebrochen" : undefined,
      ]
        .filter(Boolean)
        .join(", "),
    },
    {
      key: "hochgeladen",
      state: "done",
      time: fassung?.hochgeladen_am ?? undefined,
      detail: z.geloescht
        ? "Fehlt inzwischen im Speicher"
        : [
            groesse(z.groesse_byte),
            z.fassungen > 1 ? `${z.fassungen}. Fassung` : undefined,
            gewartet(w.fertig_am, fassung?.hochgeladen_am ?? null),
          ]
            .filter(Boolean)
            .join(", "),
    },
    {
      key: "verbucht",
      state: "done",
      time: fassung?.eingegangen_am,
      detail: quittungDa ? "Quittung bereit" : "Quittung fehlt noch",
    },
    {
      key: "erkannt",
      state: zErkannt,
      time: zErkannt === "done" ? zeitDes.erkannt : undefined,
      detail: zErkannt === "done" ? (d?.messprogramm ?? z.versuch ?? undefined) : undefined,
      ...anhalten.erkannt,
    },
    {
      key: "vereinheitlicht",
      state: zVereinheitlicht,
      time: zVereinheitlicht === "skipped" ? entfaellt : zVereinheitlicht === "done" ? zeitDes.vereinheitlicht : undefined,
      detail: k ? `${k.kanaele.length} Signale, ${zahl(k.datei.abtastrate_hz)} Hz` : undefined,
      ...anhalten.vereinheitlicht,
    },
    {
      key: "gerechnet",
      state: zGerechnet,
      time: zGerechnet === "skipped" ? entfaellt : zGerechnet === "done" ? zeitDes.gerechnet : undefined,
      detail:
        zGerechnet === "done"
          ? [
              k?.datei.anzahl_schwingspiele != null ? `${ganz(k.datei.anzahl_schwingspiele)} Schwingspiele` : undefined,
              w.gerechnet_mit ? `Version ${w.gerechnet_mit}` : undefined,
            ]
              .filter(Boolean)
              .join(", ")
          : z.status === "abgebrochen"
            ? "Keine Kennwerte aus einer abgebrochenen Messung"
            : undefined,
      ...anhalten.gerechnet,
    },
    // Freigegeben zählt erst, wenn die Untersuchung durch ist: Ein neuer Lauf stellt es zurück
    w.sichtbar_seit && zGerechnet === "done"
      ? {
          key: "freigegeben",
          state: "done",
          time: w.sichtbar_seit,
          detail: [`Version ${w.freigegeben_mit}`, w.freigegeben_von].filter(Boolean).join(", "),
        }
      : zGerechnet === "done"
        ? {
            key: "freigegeben",
            state: "pending",
            time: "offen",
            detail: `Version ${w.gerechnet_mit} ist noch nicht freigegeben`,
          }
        : zGerechnet === "skipped" || zGerechnet === "halted"
          ? { key: "freigegeben", state: "skipped", time: entfaellt }
          : { key: "freigegeben", state: "pending" },
    abgeholt
      ? { key: "quittung", state: "done", time: w.abgeholt_am ?? undefined, detail: `von ${z.pruefstand}` }
      : !quittungDa
        ? { key: "quittung", state: "pending", time: "offen", detail: "Noch keine Quittung bereit" }
        : schweigt
          ? {
              key: "quittung",
              state: "warning",
              time: "offen",
              detail: w.letzter_kontakt
                ? `${z.pruefstand} meldet sich seit ${DATUM.format(new Date(w.letzter_kontakt))} nicht`
                : `${z.pruefstand} hat sich noch nie gemeldet`,
            }
          : { key: "quittung", state: "pending", time: "offen", detail: `Beim nächsten Durchlauf von ${z.pruefstand}` },
    w.lokal_geloescht_am
      ? {
          key: "geloescht",
          state: "done",
          time: w.lokal_geloescht_am,
          detail: GRUND[w.lokal_geloescht_grund ?? ""],
        }
      : abgeholt
        ? {
            key: "geloescht",
            state: "pending",
            time: w.aufbewahrung_tage !== null && w.abgeholt_am ? `ab ${frist(w.abgeholt_am, w.aufbewahrung_tage)}` : "später",
            detail:
              w.aufbewahrung_tage !== null
                ? `Nach ${ganz(w.aufbewahrung_tage)} Tagen Aufbewahrung`
                : "Nach der Aufbewahrungsfrist",
          }
        : { key: "geloescht", state: "pending", time: "später", detail: "Erst nach der Abholung der Quittung" },
  ];

  // Zeiten sind bis hier Zeitpunkte oder schon Wörter; Zeitpunkte werden lesbar
  let vorher: string | undefined;
  return schritte.map((s) => {
    let time = s.time;
    if (time && !Number.isNaN(Date.parse(time)) && /^\d{4}-/.test(time)) {
      const wert = time;
      time = zeitpunkt(wert, vorher, jetzt);
      vorher = wert;
    }
    return { ...s, label: NAMEN[s.key], time: d ? time : undefined, detail: d ? s.detail : undefined } as Schritt;
  });
}

const BEIM: Partial<Record<SchrittName, string>> = {
  erkannt: "beim Erkennen",
  vereinheitlicht: "beim Vereinheitlichen",
};

/** Ein paar Worte neben den Punkten: was an der Datei gerade wichtig ist. */
export function kurz(z: Zeile, schritte: Schritt[]): string {
  if (z.geloescht) return "fehlt im Speicher";
  const halt = schritte.find((s) => s.state === "halted");
  if (halt) return `angehalten ${BEIM[halt.key] ?? ""}`.trim();
  if (z.status === "abgebrochen") return "Messung abgebrochen";
  const warnung = schritte.find((s) => s.state === "warning");
  if (warnung && warnung.key !== "quittung") return "Fehler bei der Untersuchung";
  if (schritte.some((s) => s.state === "active")) return "wird untersucht";
  if (z.status === "eingegangen") return "wartet auf Untersuchung";
  const zustand = Object.fromEntries(schritte.map((s) => [s.key, s.state])) as Record<SchrittName, ProcessStepState>;
  if (zustand.freigegeben === "pending") return "wartet auf Freigabe";
  if (warnung?.key === "quittung") return "Quittung nicht abgeholt";
  if (zustand.quittung === "pending") return "Quittung noch nicht abgeholt";
  if (zustand.geloescht === "done") return "abgeschlossen";
  return "liegt noch auf dem Messrechner";
}
