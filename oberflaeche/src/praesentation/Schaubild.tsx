// Zeichnet ein Schaubild aus graph.ts. Ein Klick auf einen Knoten hebt ihn mit seinen
// Verbindungen hervor, der Rest tritt zurück.
import { type KeyboardEvent, useId, useState } from "react";

import { Verweis } from "../teile/Verweis";
import { Rollbar } from "./Bausteine";
import {
  type Auswahl,
  type Graph,
  type Kante,
  kantenName,
  type Knoten,
  KNOTEN_BREITE,
  KNOTEN_HOEHE,
  type KnotenArt,
  verlauf,
} from "./graph";

const FARBE: Record<KnotenArt, { fuellung: string; rand: string; wort: string }> = {
  ablauf: { fuellung: "var(--bg-surface)", rand: "var(--border-strong)", wort: "Programm oder Schritt" },
  speicher: { fuellung: "var(--info-bg)", rand: "var(--info)", wort: "Objektspeicher und Dateien" },
  datenbank: { fuellung: "var(--success-bg)", rand: "var(--success)", wort: "Datenbank" },
  daten: { fuellung: "var(--brand-bg)", rand: "var(--brand)", wort: "Signal" },
  mensch: { fuellung: "var(--bg-surface-2)", rand: "var(--text-primary)", wort: "Mensch" },
  warnung: { fuellung: "var(--warning-bg)", rand: "var(--warning)", wort: "braucht einen Entscheid" },
};

function Linie({ kante, graph, zustand, pfeil }: { kante: Kante; graph: Graph; zustand: Zustand; pfeil: string }) {
  const von = graph.knoten.find((k) => k.id === kante.von);
  const nach = graph.knoten.find((k) => k.id === kante.nach);
  if (!von || !nach) return null;
  const { pfad, x, y } = verlauf(von, nach, kante.versatz);
  const an = zustand === "an";
  return (
    <g opacity={zustand === "aus" ? 0.18 : 1}>
      <path
        d={pfad}
        fill="none"
        stroke={an ? "var(--brand)" : "var(--border-strong)"}
        strokeWidth={an ? 2.5 : 1.5}
        strokeDasharray={kante.anstoss || an ? "7 5" : undefined}
        className={an ? "motion-safe:animate-[fluss_0.9s_linear_infinite]" : undefined}
        markerEnd={`url(#${pfeil}${an ? "-an" : ""})`}
      />
      {kante.text ? (
        <text
          x={x}
          y={y + ((kante.versatz ?? 0) > 0 ? 16 : -7)}
          textAnchor="middle"
          fontSize="13"
          fill={an ? "var(--brand)" : "var(--text-muted)"}
          stroke="var(--bg-page)"
          strokeWidth="5"
          paintOrder="stroke"
        >
          {kante.text}
        </text>
      ) : null}
    </g>
  );
}

type Zustand = "an" | "aus" | "ruhig";

function Kasten({ k, zustand, gewaehlt, waehle }: { k: Knoten; zustand: Zustand; gewaehlt: boolean; waehle?: () => void }) {
  const hoehe = k.hoehe ?? KNOTEN_HOEHE;
  const farbe = FARBE[k.art];
  const mitte = k.y + hoehe / 2;
  const taste = (e: KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    waehle?.();
  };
  return (
    <g
      opacity={zustand === "aus" ? 0.3 : 1}
      className={waehle ? "cursor-pointer" : undefined}
      {...(waehle
        ? { role: "button", tabIndex: 0, "aria-pressed": gewaehlt, "aria-label": k.titel, onClick: waehle, onKeyDown: taste }
        : {})}
    >
      <rect
        x={k.x}
        y={k.y}
        width={KNOTEN_BREITE}
        height={hoehe}
        rx={k.art === "speicher" || k.art === "datenbank" ? 16 : 6}
        fill={farbe.fuellung}
        stroke={zustand === "an" ? "var(--brand)" : farbe.rand}
        strokeWidth={gewaehlt ? 3.5 : zustand === "an" ? 2.5 : 1.25}
      />
      <text x={k.x + KNOTEN_BREITE / 2} y={k.unter ? mitte - 3 : mitte + 5} textAnchor="middle" fontSize="15" fontWeight="600" fill="var(--text-primary)">
        {k.titel}
      </text>
      {k.unter ? (
        <text x={k.x + KNOTEN_BREITE / 2} y={mitte + 16} textAnchor="middle" fontSize="12" fill="var(--text-secondary)">
          {k.unter}
        </text>
      ) : null}
    </g>
  );
}

function Pfeilspitze({ id, farbe }: { id: string; farbe: string }) {
  return (
    <marker id={id} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill={farbe} />
    </marker>
  );
}

/** Das Bild allein. Ohne `auswahl` ist alles gleich stark. */
export function Schaubild({
  graph,
  name,
  auswahl,
  gewaehlt,
  waehle,
}: {
  graph: Graph;
  name: string;
  auswahl?: Auswahl;
  gewaehlt?: string;
  waehle?: (id: string) => void;
}) {
  const pfeil = `pfeil${useId().replaceAll(/[^\w-]/g, "")}`;
  const zustand = (drin: boolean | undefined): Zustand => (drin === undefined ? "ruhig" : drin ? "an" : "aus");
  const arten = [...new Set(graph.knoten.map((k) => k.art))];
  return (
    <figure className="flex min-w-0 flex-col gap-2">
      {/* Auf schmalen Bildschirmen lieber rollen als unlesbar klein */}
      <Rollbar name={name}>
        <svg viewBox={`0 0 ${graph.breite} ${graph.hoehe}`} className="w-full min-w-[56rem]">
          <defs>
            <Pfeilspitze id={pfeil} farbe="var(--border-strong)" />
            <Pfeilspitze id={`${pfeil}-an`} farbe="var(--brand)" />
          </defs>
          {graph.felder?.map((f) => (
            <g key={f.titel}>
              <rect x={f.x} y={f.y} width={f.breite} height={f.hoehe} rx="12" fill="none" stroke="var(--border-strong)" strokeDasharray="2 5" />
              <text x={f.x + 14} y={f.y + 22} fontSize="14" fontWeight="600" fill="var(--text-muted)">
                {f.titel}
              </text>
            </g>
          ))}
          {graph.kanten.map((k) => (
            <Linie key={kantenName(k)} kante={k} graph={graph} pfeil={pfeil} zustand={zustand(auswahl?.kanten.has(kantenName(k)))} />
          ))}
          {graph.knoten.map((k) => (
            <Kasten
              key={k.id}
              k={k}
              gewaehlt={k.id === gewaehlt}
              zustand={zustand(auswahl?.knoten.has(k.id))}
              waehle={waehle ? () => waehle(k.id) : undefined}
            />
          ))}
        </svg>
      </Rollbar>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        {arten.map((a) => (
          <span key={a} className="inline-flex items-center gap-1.5">
            <span className="size-3 rounded-sm border" style={{ background: FARBE[a].fuellung, borderColor: FARBE[a].rand }} />
            {FARBE[a].wort}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

/** Ein Schaubild, dessen Knoten sich erklären lassen. Zu Beginn ist `beginn` gewählt. */
export function Erklaerbild({
  graph,
  name,
  beginn,
  hebe,
}: {
  graph: Graph;
  name: string;
  beginn: string;
  hebe: (g: Graph, id: string) => Auswahl;
}) {
  const [id, setId] = useState(beginn);
  const [geklickt, setGeklickt] = useState(false);
  const k = graph.knoten.find((einer) => einer.id === id);
  return (
    <div className="flex flex-col gap-4">
      <Schaubild
        graph={graph}
        name={name}
        gewaehlt={id}
        auswahl={geklickt ? hebe(graph, id) : undefined}
        waehle={(neu) => {
          setGeklickt(!(geklickt && neu === id));
          setId(neu);
        }}
      />
      {k ? (
        <div className="min-h-24 rounded-surface border border-subtle bg-surface p-4" aria-live="polite">
          <p className="font-semibold">{k.titel}</p>
          <p>{k.text}</p>
          {k.formel ? <p className="mt-1 font-mono text-sm">{k.formel}</p> : null}
          {k.verweis ? (
            <p className="mt-1 text-sm">
              <Verweis zu={k.verweis.zu}>{k.verweis.text}</Verweis>
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
