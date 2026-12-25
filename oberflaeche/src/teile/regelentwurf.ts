// Regeln bearbeiten: aus einer geltenden Regel einen Entwurf machen, aus dem Entwurf den
// Vorschlag an die Schnittstelle, und in Worten sagen, was sich gegenüber dem Geltenden ändert.
// Ohne Oberfläche, damit es sich prüfen lässt.
import type { Schemas } from "../api/client";

export type Grundregel = Schemas["GrundregelInhalt"];
export type Ausnahme = Schemas["AusnahmeInhalt"];
type Messprogramm = Schemas["Messprogramm"];

/** Bewusst nicht verwenden: ein Kanal, den die Regel kennt und auslässt. */
export const OHNE = "ohne";
/** In einer Ausnahme: so, wie die Regel des Programms es sagt. */
export const WIE_REGEL = "";

/** Eine Zeile der Kanaltabelle. signal: ein Signal, OHNE oder (bei einer Ausnahme) WIE_REGEL. */
export interface Zeile {
  kanal: string;
  signal: string;
  pflicht: boolean;
  festeEinheit: string; // leer: aus der Datei, sonst die feste
}

export interface Entwurf {
  name: string;
  gruppe: string;
  einheit: string; // Eigenschaft des Kanals mit seiner Einheit, leer: keine
  zeilen: Zeile[];
  stammdaten: Record<string, string>;
}

export function leererEntwurf(stammdaten: readonly string[]): Entwurf {
  return { name: "", gruppe: "", einheit: "", zeilen: [], stammdaten: Object.fromEntries(stammdaten.map((s) => [s, ""])) };
}

/** Die geltende Regel als Entwurf, zum Ändern. */
export function entwurfAus(p: Messprogramm, stammdaten: readonly string[]): Entwurf {
  return {
    name: p.name,
    gruppe: p.gruppe,
    einheit: p.einheit_steht_in ?? "",
    zeilen: [
      ...p.kanaele.map((k) => ({ kanal: k.kanal, signal: k.signal, pflicht: k.pflicht, festeEinheit: k.feste_einheit ?? "" })),
      ...p.ohne.map((kanal) => ({ kanal, signal: OHNE, pflicht: false, festeEinheit: "" })),
    ],
    stammdaten: Object.fromEntries(stammdaten.map((s) => [s, p.stammdaten[s] ?? ""])),
  };
}

const sauber = (text: string) => text.trim();

/** Der Entwurf als Grundregel für die Schnittstelle. Leere Zeilen fallen weg. */
export function alsGrundregel(e: Entwurf): Grundregel {
  const zeilen = e.zeilen.filter((z) => sauber(z.kanal) !== "" && z.signal !== WIE_REGEL);
  const zugeordnet = zeilen.filter((z) => z.signal !== OHNE);
  return {
    gruppe: sauber(e.gruppe),
    kanaele: Object.fromEntries(zugeordnet.map((z) => [sauber(z.kanal), z.signal])),
    pflicht: zugeordnet.filter((z) => z.pflicht).map((z) => sauber(z.kanal)),
    stammdaten: Object.fromEntries(
      Object.entries(e.stammdaten)
        .map(([z, q]) => [z, sauber(q)])
        .filter(([, q]) => q !== ""),
    ),
    einheit: sauber(e.einheit) || null,
    ohne: zeilen.filter((z) => z.signal === OHNE).map((z) => sauber(z.kanal)),
    feste_einheiten: Object.fromEntries(
      zugeordnet.filter((z) => z.festeEinheit !== "").map((z) => [sauber(z.kanal), z.festeEinheit]),
    ),
  };
}

/** Die Zeilen einer Ausnahme: jeder Kanal der Regel, dazu, was der Prüfstand anders hat. */
export function zeilenDerAusnahme(p: Messprogramm, a?: Schemas["AusnahmeAus"]): Zeile[] {
  const zeilen: Zeile[] = [...p.kanaele.map((k) => k.kanal), ...p.ohne].map((kanal) => ({
    kanal,
    signal: a?.ohne.includes(kanal) ? OHNE : (a?.kanaele[kanal] ?? WIE_REGEL),
    pflicht: false,
    festeEinheit: a?.feste_einheiten[kanal] ?? "",
  }));
  const bekannt = new Set(zeilen.map((z) => z.kanal));
  for (const [kanal, signal] of Object.entries(a?.kanaele ?? {})) {
    if (!bekannt.has(kanal)) zeilen.push({ kanal, signal, pflicht: false, festeEinheit: a?.feste_einheiten[kanal] ?? "" });
  }
  return zeilen;
}

/** Die Zeilen als Ausnahme: nur, was vom Programm abweicht. */
export function alsAusnahme(p: Messprogramm, zeilen: readonly Zeile[]): Ausnahme {
  const regel = new Map(p.kanaele.map((k) => [k.kanal, k]));
  const kanaele: Record<string, string> = {};
  const ohne: string[] = [];
  const feste: Record<string, string> = {};
  for (const z of zeilen) {
    const kanal = sauber(z.kanal);
    if (kanal === "") continue;
    if (z.signal === OHNE) {
      if (!p.ohne.includes(kanal)) ohne.push(kanal);
      continue;
    }
    if (z.signal !== WIE_REGEL && z.signal !== regel.get(kanal)?.signal) kanaele[kanal] = z.signal;
    if (z.festeEinheit !== "" && z.festeEinheit !== (regel.get(kanal)?.feste_einheit ?? "")) feste[kanal] = z.festeEinheit;
  }
  return { kanaele, ohne, feste_einheiten: feste };
}

/** Welche Einheiten zu einem Signal passen: die seiner Messgrösse, die sich umrechnen lassen. */
export function einheitenFuer(signal: string, r: Pick<Schemas["Regeln"], "signale" | "umrechnungen">): string[] {
  const groesse = r.signale.find((s) => s.signal === signal)?.messgroesse;
  return groesse ? r.umrechnungen.filter((u) => u.messgroesse === groesse).map((u) => u.einheit) : [];
}

const liste = (werte: readonly string[]) => werte.map((w) => `«${w}»`).join(", ");

function abbildung(art: string, alt: Record<string, string>, neu: Record<string, string>): string[] {
  const saetze: string[] = [];
  for (const [k, wert] of Object.entries(neu)) {
    if (!(k in alt)) saetze.push(`${art} «${k}» neu: ${wert}`);
    else if (alt[k] !== wert) saetze.push(`${art} «${k}»: ${alt[k]} → ${wert}`);
  }
  for (const k of Object.keys(alt)) if (!(k in neu)) saetze.push(`${art} «${k}» entfällt (war ${alt[k]})`);
  return saetze;
}

function menge(art: string, alt: readonly string[], neu: readonly string[]): string[] {
  const dazu = neu.filter((x) => !alt.includes(x));
  const weg = alt.filter((x) => !neu.includes(x));
  return [...(dazu.length ? [`${art} neu: ${liste(dazu)}`] : []), ...(weg.length ? [`${art} entfällt: ${liste(weg)}`] : [])];
}

/** Was ein Vorschlag gegenüber der geltenden Grundregel ändert, in Sätzen. Ohne alte: neu. */
export function unterschiedeGrundregel(alt: Grundregel | undefined, neu: Grundregel): string[] {
  if (!alt) return ["Neues Messprogramm"];
  return [
    ...(alt.gruppe !== neu.gruppe ? [`Gruppe: «${alt.gruppe}» → «${neu.gruppe}»`] : []),
    ...abbildung("Kanal", alt.kanaele, neu.kanaele),
    ...menge("Pflicht", alt.pflicht, neu.pflicht),
    ...menge("Nicht verwendet", alt.ohne ?? [], neu.ohne ?? []),
    ...abbildung("Feste Einheit", alt.feste_einheiten ?? {}, neu.feste_einheiten ?? {}),
    ...abbildung("Dateikopf", alt.stammdaten, neu.stammdaten),
    ...((alt.einheit ?? null) !== (neu.einheit ?? null)
      ? [`Einheit am Kanal: ${alt.einheit ? `«${alt.einheit}»` : "keine"} → ${neu.einheit ? `«${neu.einheit}»` : "keine"}`]
      : []),
  ];
}

export function unterschiedeAusnahme(alt: Ausnahme | undefined, neu: Ausnahme): string[] {
  const vorher: Ausnahme = alt ?? { kanaele: {}, ohne: [], feste_einheiten: {} };
  return [
    ...(alt ? [] : ["Neue Ausnahme"]),
    ...abbildung("Kanal", vorher.kanaele ?? {}, neu.kanaele ?? {}),
    ...menge("Nicht verwendet", vorher.ohne ?? [], neu.ohne ?? []),
    ...abbildung("Feste Einheit", vorher.feste_einheiten ?? {}, neu.feste_einheiten ?? {}),
  ];
}

/** Die geltende Grundregel eines Programms im Format eines Vorschlags. */
export function grundregelVon(p: Messprogramm): Grundregel {
  return {
    gruppe: p.gruppe,
    kanaele: Object.fromEntries(p.kanaele.map((k) => [k.kanal, k.signal])),
    pflicht: p.kanaele.filter((k) => k.pflicht).map((k) => k.kanal),
    stammdaten: p.stammdaten,
    einheit: p.einheit_steht_in,
    ohne: p.ohne,
    feste_einheiten: Object.fromEntries(p.kanaele.filter((k) => k.feste_einheit).map((k) => [k.kanal, k.feste_einheit as string])),
  };
}
