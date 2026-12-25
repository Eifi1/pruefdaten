// Die Präsentation zu Architektur und Datenfluss. Blättern mit den Knöpfen, den Pfeiltasten
// oder einem Presenter (Bild auf, Bild ab). Jede Folie hat ihre eigene Adresse.
import { Button } from "@eifi1/ui-kit";
import { ChevronLeft, ChevronRight, Maximize, Minimize } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { type Folie, FOLIEN } from "./folien";

const ZIEL: Record<string, ((n: number) => number) | undefined> = {
  ArrowRight: (n) => n + 1,
  PageDown: (n) => n + 1,
  ArrowLeft: (n) => n - 1,
  PageUp: (n) => n - 1,
  Home: () => 0,
  End: () => FOLIEN.length - 1,
};

function imEingabefeld(ziel: EventTarget | null): boolean {
  return ziel instanceof HTMLElement && ziel.closest("input, textarea, select, [role=slider], [role=dialog], [role=menu]") !== null;
}

/** Ob das Element den ganzen Bildschirm füllt, und der Knopf, der das wechselt. */
function useVollbild() {
  const element = useRef<HTMLDivElement>(null);
  const [voll, setVoll] = useState(false);
  useEffect(() => {
    const merke = () => setVoll(document.fullscreenElement !== null);
    document.addEventListener("fullscreenchange", merke);
    return () => document.removeEventListener("fullscreenchange", merke);
  }, []);
  const wechsle = () =>
    void (document.fullscreenElement ? document.exitFullscreen() : element.current?.requestFullscreen())?.catch(() => undefined);
  return { element, voll, wechsle };
}

function Leiste({ n, gehe }: { n: number; gehe: (n: number) => void }) {
  return (
    <nav aria-label="Folien" className="flex items-center gap-3 border-t border-subtle bg-page py-3 md:sticky md:bottom-0">
      <Button variant="ghost" onClick={() => gehe(n - 1)} disabled={n === 0}>
        <ChevronLeft className="size-4" aria-hidden="true" />
        Zurück
      </Button>
      <label className="flex min-w-0 flex-1 items-center justify-center gap-2 text-sm text-muted">
        <span className="tabular-nums whitespace-nowrap">
          {n + 1} von {FOLIEN.length}
        </span>
        <select
          className="min-w-0 rounded-control border border-subtle bg-surface px-2 py-1 text-primary"
          aria-label="Folie wählen"
          value={n}
          onChange={(e) => gehe(Number(e.target.value))}
        >
          {FOLIEN.map((f, i) => (
            <option key={f.name} value={i}>
              {f.titel}
            </option>
          ))}
        </select>
      </label>
      <Button variant="accent" onClick={() => gehe(n + 1)} disabled={n === FOLIEN.length - 1}>
        Weiter
        <ChevronRight className="size-4" aria-hidden="true" />
      </Button>
    </nav>
  );
}

function Blatt({ folie, n }: { folie: Folie; n: number }) {
  const navigiere = useNavigate();
  const stand = useAbfrage<Schemas["Stand"]>("/api/stand", undefined, { alleSekunden: 10 });
  const { element, voll, wechsle } = useVollbild();
  const titel = useRef<HTMLHeadingElement>(null);

  const gehe = (ziel: number) => {
    if (ziel === n || !FOLIEN[ziel]) return;
    void navigiere(`/architektur/${FOLIEN[ziel].name}`);
    // Vorleseprogramme lesen so die neue Folie, und sie beginnt oben
    titel.current?.focus({ preventScroll: true });
    titel.current?.scrollIntoView?.({ block: "center" });
  };
  const beiTaste = useEffectEvent((e: globalThis.KeyboardEvent) => {
    const ziel = ZIEL[e.key]?.(n);
    if (ziel === undefined || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || imEingabefeld(e.target)) return;
    e.preventDefault();
    gehe(ziel);
  });
  useEffect(() => {
    const hoere = (e: globalThis.KeyboardEvent) => beiTaste(e);
    window.addEventListener("keydown", hoere);
    return () => window.removeEventListener("keydown", hoere);
  }, []);

  return (
    <div ref={element} className={voll ? "overflow-y-auto bg-page" : undefined}>
      <div className={`mx-auto flex w-full flex-col gap-6 p-4 md:p-6 ${voll ? "min-h-screen max-w-[100rem]" : "max-w-7xl"}`}>
        <header className="flex items-start justify-between gap-4">
          <h1 ref={titel} tabIndex={-1} className="text-2xl font-semibold outline-none md:text-3xl">
            {folie.titel}
          </h1>
          <Button variant="ghost" size="sm" onClick={wechsle}>
            {voll ? <Minimize className="size-4" aria-hidden="true" /> : <Maximize className="size-4" aria-hidden="true" />}
            {voll ? "Vollbild beenden" : "Vollbild"}
          </Button>
        </header>
        <div key={folie.name} className="flex min-w-0 flex-1 flex-col gap-6">
          <folie.Inhalt stand={stand.data} />
        </div>
        <Leiste n={n} gehe={gehe} />
      </div>
    </div>
  );
}

export function Praesentation() {
  const { folie: name } = useParams();
  const n = name === undefined ? 0 : FOLIEN.findIndex((f) => f.name === name);
  if (n < 0) return <Navigate to="/architektur" replace />;
  return <Blatt folie={FOLIEN[n]} n={n} />;
}
