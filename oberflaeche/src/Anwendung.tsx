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
import { Activity, Box, Calculator, Files, Gauge, GitCompareArrows, LineChart, ListTree, LogOut, Presentation, ShieldAlert, UserRound } from "lucide-react";
import { lazy, Suspense, useEffect, useEffectEvent, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router";

import { useAbfrage, useIch } from "./api/abfragen";
import { type Beginn, beginne, meldeAb, RUECKWEG, werde, type Wie } from "./api/anmeldung";
import { beobachteAbmeldung } from "./api/client";
import { type LiveZustand, useLiveAktualisierung } from "./api/live";
import { useSimulation } from "./api/simulation";
import { lesen } from "./api/wege";
import { useApplyContrast, useApplyPalette, useApplyTextSize, useApplyTheme, useTheme } from "./erscheinung";
import { Anmeldung } from "./seiten/Anmeldung";
import { Stand } from "./seiten/Stand";

// Jede Seite ausser Anmeldung und Stand wird erst geladen, wenn man sie öffnet. So bleibt
// der erste Abruf klein, und die Diagramme kommen nur mit den Seiten, die sie zeigen.
const Datei = lazy(() => import("./seiten/Datei").then((m) => ({ default: m.Datei })));
const Dateien = lazy(() => import("./seiten/Dateien").then((m) => ({ default: m.Dateien })));
const FeRechnung = lazy(() => import("./seiten/FeRechnung").then((m) => ({ default: m.FeRechnung })));
const FeRechnungen = lazy(() => import("./seiten/FeRechnungen").then((m) => ({ default: m.FeRechnungen })));
const Praesentation = lazy(() => import("./praesentation/Praesentation").then((m) => ({ default: m.Praesentation })));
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
const Zugang = lazy(() => import("./seiten/Zugang").then((m) => ({ default: m.Zugang })));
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

function Rahmen({ wie }: { wie: Wie }) {
  const thema = useTheme();
  const ich = useIch();
  // Angemeldet, aber ohne die Rolle «lesen»: Dann gibt es nur die Seite, die das erklärt
  const ohneZugang = ich.data !== undefined && !ich.data.rollen.includes("lesen");
  const live = useLiveAktualisierung(ich.data !== undefined && !ohneZugang);
  const offen = useAbfrage(ich.isPending || ohneZugang ? null : lesen("/api/stand/offen"), { alleSekunden: 10 });
  const simulation = useSimulation();

  const navigation: AppShellNavItem[] = ohneZugang ? [] : [
    { to: "/", label: "Stand", icon: Activity, end: true },
    { to: "/dateien", label: "Dateien", icon: Files },
    { to: "/quarantaene", label: "Quarantäne", icon: ShieldAlert, count: offen.data ? offen.data.quarantaene + offen.data.fehlgeschlagen || null : null },
    { to: "/versuche", label: "Versuche", icon: LineChart },
    { to: "/vergleiche", label: "Vergleiche", icon: GitCompareArrows },
    { to: "/fe-rechnungen", label: "FE-Rechnungen", icon: Box },
    { to: "/rechenvorschriften", label: "Rechenvorschriften", icon: Calculator },
    { to: "/regeln", label: "Regeln", icon: ListTree },
    // Nur in der Entwicklung gibt es simulierte Prüfstände
    ...(simulation.data ? [{ to: "/pruefstaende", label: "Prüfstände", icon: Gauge }] : []),
    { to: "/architektur", label: "Architektur", icon: Presentation },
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
              {ohneZugang ? null : <LiveStatus state={live} title={LIVE_ERKLAERUNG[live]} className="text-sm text-muted" />}
              {Entwicklungsmenue && wie.art === "lokal" ? (
                <Suspense fallback={null}>
                  <Entwicklungsmenue personen={wie.personen} />
                </Suspense>
              ) : null}
              {ich.data ? (
                <Link
                  to="/zugang"
                  className="inline-flex items-center gap-1 text-sm text-muted hover:underline"
                  aria-label={`Mein Zugang: ${ich.data.name}`}
                  title={`Rollen: ${ich.data.rollen.join(", ") || "keine"}`}
                >
                  <UserRound className="size-4" aria-hidden="true" />
                  <span className="hidden sm:inline">{ich.data.name}</span>
                </Link>
              ) : null}
              <ThemeToggle mode={thema.mode} onToggle={thema.toggle} />
              <Button variant="ghost" size="sm" onClick={() => void meldeAb()}>
                <LogOut className="size-4" aria-hidden="true" />
                Abmelden
              </Button>
            </>
          }
        />
      }
    >
      <Suspense fallback={<Spinner label="Wird geladen" showLabel />}>
        {/* Erst wissen, wer es ist: Sonst fragte die Seite, was die Person nicht sehen darf */}
        {ich.isPending ? (
          <Spinner label="Wird geladen" showLabel />
        ) : ohneZugang ? (
          <Zugang />
        ) : (
        <Routes>
          <Route path="zugang" element={<Zugang />} />
          <Route index element={<Stand />} />
          <Route path="dateien" element={<Dateien />} />
          <Route path="dateien/:dateiId" element={<Datei />} />
          <Route path="quarantaene" element={<Quarantaene />} />
          <Route path="versuche" element={<Versuche />} />
          <Route path="versuche/:versuchId" element={<Versuch />} />
          <Route path="vergleiche" element={<Vergleiche />} />
          <Route path="vergleiche/:vergleichId" element={<Vergleich />} />
          <Route path="fe-rechnungen" element={<FeRechnungen />} />
          <Route path="fe-rechnungen/:rechnungId" element={<FeRechnung />} />
          <Route path="rechenvorschriften" element={<Rechenvorschriften />} />
          <Route path="rechenvorschriften/:version" element={<Quelltext />} />
          <Route path="regeln" element={<Regeln />} />
          <Route path="architektur/:folie?" element={<Praesentation />} />
          <Route path="pruefstaende" element={<Pruefstaende />} />
          {/* Einen Augenblick lang noch die Adresse der Rückkehr, bis der Wechsel zurück gilt */}
          <Route path={RUECKWEG.slice(1)} element={null} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        )}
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
  const navigiere = useNavigate();
  const [beginn, setBeginn] = useState<Partial<Beginn> | null>(null);
  const [versuch, setVersuch] = useState(0);
  useEffect(
    () =>
      beobachteAbmeldung(() => {
        zwischenspeicher.clear();
        setBeginn((b) => ({ ...b, angemeldet: false, fehler: undefined }));
      }),
    [zwischenspeicher],
  );
  // Ein Ereignis des Effekts: navigiere ist nach jedem Seitenwechsel eine andere Funktion, und
  // begonnen wird nur einmal
  const begonnen = useEffectEvent((b: Beginn) => {
    if (b.zurueck !== undefined) void navigiere(b.zurueck, { replace: true });
    setBeginn(b);
  });
  useEffect(() => {
    let gilt = true;
    beginne().then(
      (b) => {
        if (gilt) begonnen(b);
      },
      (grund: unknown) => {
        if (gilt) setBeginn({ fehler: grund instanceof Error ? grund.message : "Die Schnittstelle antwortet nicht" });
      },
    );
    return () => {
      gilt = false;
    };
  }, [versuch]);

  if (beginn === null) return <Spinner label="Wird geladen" />;
  if (beginn.angemeldet && beginn.wie) return <Rahmen wie={beginn.wie} />;
  return (
    <Anmeldung
      wie={beginn.wie}
      fehler={beginn.fehler}
      beiPerson={(p) => {
        werde(p);
        setBeginn((b) => ({ ...b, angemeldet: true }));
      }}
      nochmals={() => {
        setBeginn(null);
        setVersuch((n) => n + 1);
      }}
    />
  );
}
