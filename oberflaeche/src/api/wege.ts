// Eine Anfrage an die Schnittstelle: der Weg, wie er in ihrer Beschreibung steht, und die
// Angaben dazu. Welche Angaben ein Weg braucht und was er antwortet, folgt aus schema.d.ts.
// Ändert sich die Schnittstelle, meldet es der Typprüfer an jeder Stelle, die sie nutzt.
import type { paths } from "./schema";

export type Art = "get" | "post" | "patch" | "put" | "delete";

type MitAntwort = { responses: { 200: { content: { "application/json": unknown } } } };

/** Die Wege, die es in dieser Art gibt. */
export type Weg<A extends Art> = {
  [W in keyof paths]: paths[W] extends Record<A, MitAntwort> ? W : never;
}[keyof paths];

/** Was ein Weg antwortet. */
export type Antwort<A extends Art, W extends Weg<A>> = paths[W][A] extends {
  responses: { 200: { content: { "application/json": infer T } } };
}
  ? T
  : never;

type Pfad<V> = V extends { parameters: { path: infer P } } ? P : undefined;
type Suche<V> = V extends { parameters: { query?: infer S } } ? S : undefined;
type Inhalt<V> = V extends { requestBody: { content: { "application/json": infer I } } } ? I : undefined;

/** Fehlt in der Beschreibung etwas, darf man es nicht angeben. Ist alles darin freiwillig, darf es fehlen. */
type Feld<Name extends string, T> = [T] extends [undefined]
  ? { [N in Name]?: undefined }
  : Record<never, never> extends T
    ? { [N in Name]?: T }
    : { [N in Name]: T };

export type Angaben<A extends Art, W extends Weg<A>> = Feld<"pfad", Pfad<paths[W][A]>> &
  Feld<"suche", Suche<paths[W][A]>> &
  Feld<"inhalt", Inhalt<paths[W][A]>>;

/** Braucht ein Weg nichts, geht es auch ohne Angaben. */
type Wahlweise<T> = Record<never, never> extends T ? [angaben?: T] : [angaben: T];

type Einzelwert = string | number | boolean | null | undefined;
/** Eine Liste wird zu wiederholten Parametern: status=a&status=b. */
export type Suchangaben = Record<string, Einzelwert | readonly Einzelwert[]>;

/** Eine fertige Anfrage. T steht nur im Typ: was die Schnittstelle darauf antwortet. */
export interface Anfrage<T> {
  readonly art: Art;
  readonly weg: string;
  readonly suche: Suchangaben;
  readonly inhalt?: unknown;
  readonly antwort?: T;
}

export function anfrage<A extends Art, W extends Weg<A>>(
  art: A,
  weg: W,
  ...[angaben]: Wahlweise<Angaben<A, W>>
): Anfrage<Antwort<A, W>> {
  const { pfad, suche, inhalt } = (angaben ?? {}) as {
    pfad?: Record<string, string | number>;
    suche?: Suchangaben;
    inhalt?: unknown;
  };
  return {
    art,
    weg: String(weg).replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(String(pfad?.[name]))),
    suche: suche ?? {},
    inhalt,
  };
}

/** Kurz für das Häufigste: etwas lesen. */
export function lesen<W extends Weg<"get">>(
  weg: W,
  ...angaben: Wahlweise<Angaben<"get", W>>
): Anfrage<Antwort<"get", W>> {
  return anfrage("get", weg, ...angaben);
}

/** Die Adresse mit den Suchangaben. Was leer ist, fehlt darin. */
export function adresse({ weg, suche }: Pick<Anfrage<unknown>, "weg" | "suche">): string {
  const parameter = new URLSearchParams();
  for (const [name, werte] of Object.entries(suche)) {
    for (const wert of Array.isArray(werte) ? werte : [werte]) {
      if (wert !== null && wert !== undefined && wert !== "") parameter.append(name, String(wert));
    }
  }
  const text = parameter.toString();
  return text ? `${weg}?${text}` : weg;
}
