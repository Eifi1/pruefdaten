import {
  AppShell,
  Button,
  LiveStatus,
  Spinner,
  ThemeToggle,
  TopBar,
  TopBarBrand,
  type AppShellNavItem,
} from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";
import { Activity, Calculator, Files, Gauge, GitCompareArrows, LineChart, ListTree, LogOut, ShieldAlert } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router";

import { useAbfrage, useIch } from "./api/abfragen";
import { beobachteAbmeldung, kennwort, meldeAb, merkeKennwort, type Schemas } from "./api/client";
import { holePersonen, startPerson } from "./api/entwicklung";
import { type LiveZustand, useLiveAktualisierung } from "./api/live";
import { useSimulation } from "./api/simulation";
import { useApplyContrast, useApplyPalette, useApplyTextSize, useApplyTheme, useTheme } from "./erscheinung";
import { Anmeldung } from "./seiten/Anmeldung";
import { Stand } from "./seiten/Stand";

// Jede Seite ausser Anmeldung und Stand wird erst geladen, wenn man sie öffnet. So bleibt
// der erste Abruf klein, und die Diagramme kommen nur mit den Seiten, die sie zeigen.
const Datei = lazy(() => import("./seiten/Datei").then((m) => ({ default: m.Datei })));
const Dateien = lazy(() => import("./seiten/Dateien").then((m) => ({ default: m.Dateien })));
const Quarantaene = lazy(() => import("./seiten/Quarantaene").then((m) => ({ default: m.Quarantaene })));
const Rechenvorschriften = lazy(() =>
  import("./seiten/Rechenvorschriften").then((m) => ({ default: m.Rechenvorschriften })),
);
const Quelltext = lazy(() => import("./seiten/Quelltext").then((m) => ({ default: m.Quelltext })));
const Pruefstaende = lazy(() => import("./seiten/Pruefstaende").then((m) => ({ default: m.Pruefstaende })));
const Regeln = lazy(() => import("./seiten/Regeln").then((m) => ({ default: m.Regeln })));
const Versuch = lazy(() => import("./seiten/Versuch").then((m) => ({ default: m.Versuch })));
const Vergleich = lazy(() => import("./seiten/Vergleich").then((m) => ({ default: m.Vergleich })));
const Vergleiche = lazy(() => import("./seiten/Vergleiche").then((m) => ({ default: m.Vergleiche })));
const Versuche = lazy(() => import("./seiten/Versuche").then((m) => ({ default: m.Versuche })));

// Nur in der Entwicklung, im Bau fällt der Teil ganz weg
const Entwicklungsmenue = import.meta.env.DEV ? lazy(() => import("./teile/Entwicklungsmenue")) : null;

function Zeichen() {
  return (
    <svg viewBox="0 0 32 32" className="size-7 text-brand" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="currentColor" />
      <path
        d="M4 16c3-9 6-9 8 0s5 9 8 0 5-9 8 0"
        fill="none"
        stroke="white"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** Was der Zustand des Live-Stroms für die Seiten heisst, beim Darüberfahren. */
const LIVE_ERKLAERUNG: Record<LiveZustand, string> = {
  live: "Änderungen erscheinen sofort",
  connecting: "Bis dahin fragen die Seiten alle 10 Sekunden neu",
  disconnected: "Die Seiten fragen alle 10 Sekunden neu",
};

function Rahmen() {
  const thema = useTheme();
  const live = useLiveAktualisierung();
  const ich = useIch();
  const stand = useAbfrage<Schemas["Stand"]>("/api/stand", undefined, { alleSekunden: 10 });
  const offen = (stand.data?.dateien.quarantaene ?? 0) + (stand.data?.fehlgeschlagen.length ?? 0);
  const simulation = useSimulation();

  const navigation: AppShellNavItem[] = [
    { to: "/", label: "Stand", icon: Activity, end: true },
    { to: "/dateien", label: "Dateien", icon: Files },
    { to: "/quarantaene", label: "Quarantäne", icon: ShieldAlert, count: offen || null },
    { to: "/versuche", label: "Versuche", icon: LineChart },
    { to: "/vergleiche", label: "Vergleiche", icon: GitCompareArrows },
    { to: "/rechenvorschriften", label: "Rechenvorschriften", icon: Calculator },
    { to: "/regeln", label: "Regeln", icon: ListTree },
    // Nur in der Entwicklung gibt es simulierte Prüfstände
    ...(simulation.data ? [{ to: "/pruefstaende", label: "Prüfstände", icon: Gauge }] : []),
  ];

  return (
    <AppShell
      nav={navigation}
      collapseStorageKey="pruefdaten-leiste"
      topBar={
        <TopBar
          brand={<TopBarBrand logo={<Zeichen />} name="pruefdaten" to="/" />}
          actions={
            <>
              <LiveStatus state={live} title={LIVE_ERKLAERUNG[live]} className="text-sm text-muted" />
              {Entwicklungsmenue ? (
                <Suspense fallback={null}>
                  <Entwicklungsmenue />
                </Suspense>
              ) : null}
              {ich.data ? (
                <span className="hidden text-sm text-muted sm:inline" title={`Rollen: ${ich.data.rollen.join(", ")}`}>
                  {ich.data.name}
                </span>
              ) : null}
              <ThemeToggle mode={thema.mode} onToggle={thema.toggle} />
              <Button variant="ghost" size="sm" onClick={meldeAb}>
                <LogOut className="size-4" aria-hidden="true" />
                Abmelden
              </Button>
            </>
          }
        />
      }
    >
      <Suspense fallback={<Spinner label="Wird geladen" showLabel />}>
        <Routes>
          <Route index element={<Stand />} />
          <Route path="dateien" element={<Dateien />} />
          <Route path="dateien/:dateiId" element={<Datei />} />
          <Route path="quarantaene" element={<Quarantaene />} />
          <Route path="versuche" element={<Versuche />} />
          <Route path="versuche/:versuchId" element={<Versuch />} />
          <Route path="vergleiche" element={<Vergleiche />} />
          <Route path="vergleiche/:vergleichId" element={<Vergleich />} />
          <Route path="rechenvorschriften" element={<Rechenvorschriften />} />
          <Route path="rechenvorschriften/:version" element={<Quelltext />} />
          <Route path="regeln" element={<Regeln />} />
          <Route path="pruefstaende" element={<Pruefstaende />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}

export function Anwendung() {
  useApplyTheme();
  useApplyPalette();
  useApplyTextSize({ account: null });
  useApplyContrast({ account: null });

  const zwischenspeicher = useQueryClient();
  const [angemeldet, setAngemeldet] = useState(() => kennwort() !== null);
  useEffect(
    () =>
      beobachteAbmeldung(() => {
        zwischenspeicher.clear();
        setAngemeldet(false);
      }),
    [zwischenspeicher],
  );

  // In der lokalen Entwicklung beginnt man angemeldet. Nach «Abmelden» nicht: Dort will man
  // die Anmeldung sehen
  const [sucht, setSucht] = useState(() => import.meta.env.DEV && kennwort() === null);
  useEffect(() => {
    if (!sucht) return;
    let gilt = true;
    void holePersonen().then((personen) => {
      if (!gilt) return;
      if (personen) {
        merkeKennwort(startPerson(personen).kennwort);
        setAngemeldet(true);
      }
      setSucht(false);
    });
    return () => {
      gilt = false;
    };
  }, [sucht]);

  if (sucht) return <Spinner label="Wird geladen" />;
  return angemeldet ? <Rahmen /> : <Anmeldung beiErfolg={() => setAngemeldet(true)} />;
}
