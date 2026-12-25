// Kleine Teile, aus denen die Folien bestehen.
import { Button } from "@eifi1/ui-kit";
import type { KeyboardEvent, ReactNode } from "react";

import type { Schemas } from "../api/client";

/** Was eine Folie bekommt: den Stand der laufenden Anlage, sobald er da ist. */
export interface FolienDaten {
  stand?: Schemas["Stand"];
}

export function Satz({ children }: { children: ReactNode }) {
  return <p className="max-w-4xl text-lg">{children}</p>;
}

export function Kachel({ titel, unter, children }: { titel: ReactNode; unter?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-surface border border-subtle bg-surface p-4">
      <h3 className="font-semibold">{titel}</h3>
      {unter ? <p className="text-sm text-muted">{unter}</p> : null}
      {children}
    </div>
  );
}

/** Eine Reihe von Zahlen aus der laufenden Anlage. Ohne Stand steht ein Strich da. */
export function Zahlen({ werte }: { werte: [name: string, wert: string][] }) {
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {werte.map(([name, wert]) => (
        <div key={name} className="flex flex-col-reverse rounded-surface border border-subtle bg-surface p-3">
          <dt className="text-sm text-muted">{name}</dt>
          <dd className="text-2xl font-semibold tabular-nums">{wert}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Passt der Inhalt nicht hin, rollen ihn die Pfeiltasten, statt die Folie zu wechseln. */
function rolleSelbst(e: KeyboardEvent<HTMLElement>) {
  if (e.key.startsWith("Arrow") && e.currentTarget.scrollWidth > e.currentTarget.clientWidth) e.stopPropagation();
}

/** Ein breiter Inhalt, der auf schmalen Bildschirmen für sich rollt. */
export function Rollbar({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={name} onKeyDown={rolleSelbst}>
      {children}
    </div>
  );
}

/** Eine Tabelle, die auf schmalen Bildschirmen für sich rollt. */
export function Tabelle({ name, kopf, zeilen, schmal }: { name: string; kopf: string[]; zeilen: ReactNode[][]; schmal?: boolean }) {
  return (
    <Rollbar name={name}>
      <table className={`w-full border-collapse text-left ${schmal ? "" : "min-w-[40rem]"}`}>
        <thead>
          <tr>
            {kopf.map((k) => (
              <th key={k} scope="col" className="border-b border-subtle py-2 pr-4 text-sm font-semibold text-muted">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {zeilen.map((zeile, i) => (
            <tr key={i}>
              {zeile.map((zelle, j) => (
                <td key={j} className="border-b border-subtle py-2 pr-4 align-top">
                  {zelle}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Rollbar>
  );
}

export function Fest({ children }: { children: ReactNode }) {
  return <code className="font-mono text-sm wrap-break-word">{children}</code>;
}

/** Die Schritte innerhalb einer Folie, jeder lässt sich direkt wählen. */
export function Schrittwahl({ titel, n, waehle }: { titel: string[]; n: number; waehle: (n: number) => void }) {
  return (
    <ol className="flex flex-wrap gap-2">
      {titel.map((t, i) => (
        <li key={t}>
          <Button size="sm" variant={i === n ? "accent" : "ghost"} aria-current={i === n ? "step" : undefined} onClick={() => waehle(i)}>
            {i + 1}. {t}
          </Button>
        </li>
      ))}
    </ol>
  );
}
