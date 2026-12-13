import { AppShell, Button, ThemeToggle, TopBar, TopBarBrand, type AppShellNavItem } from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";
import { Activity, Calculator, Files, LineChart, ListTree, LogOut, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router";

import { useAbfrage, useIch } from "./api/abfragen";
import { beobachteAbmeldung, kennwort, meldeAb, type Schemas } from "./api/client";
import { useApplyContrast, useApplyPalette, useApplyTextSize, useApplyTheme, useTheme } from "./erscheinung";
import { Anmeldung } from "./seiten/Anmeldung";
import { Datei } from "./seiten/Datei";
import { Dateien } from "./seiten/Dateien";
import { Quarantaene } from "./seiten/Quarantaene";
import { Rechenvorschriften } from "./seiten/Rechenvorschriften";
import { Regeln } from "./seiten/Regeln";
import { Stand } from "./seiten/Stand";
import { Versuch } from "./seiten/Versuch";
import { Versuche } from "./seiten/Versuche";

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

function Rahmen() {
  const thema = useTheme();
  const ich = useIch();
  const stand = useAbfrage<Schemas["Stand"]>("/api/stand", undefined, { alleSekunden: 10 });
  const offen = (stand.data?.dateien.quarantaene ?? 0) + (stand.data?.fehlgeschlagen.length ?? 0);

  const navigation: AppShellNavItem[] = [
    { to: "/", label: "Stand", icon: Activity, end: true },
    { to: "/dateien", label: "Dateien", icon: Files },
    { to: "/quarantaene", label: "Quarantäne", icon: ShieldAlert, count: offen || null },
    { to: "/versuche", label: "Versuche", icon: LineChart },
    { to: "/rechenvorschriften", label: "Rechenvorschriften", icon: Calculator },
    { to: "/regeln", label: "Regeln", icon: ListTree },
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
      <Routes>
        <Route index element={<Stand />} />
        <Route path="dateien" element={<Dateien />} />
        <Route path="dateien/:dateiId" element={<Datei />} />
        <Route path="quarantaene" element={<Quarantaene />} />
        <Route path="versuche" element={<Versuche />} />
        <Route path="versuche/:versuchId" element={<Versuch />} />
        <Route path="rechenvorschriften" element={<Rechenvorschriften />} />
        <Route path="regeln" element={<Regeln />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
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

  return angemeldet ? <Rahmen /> : <Anmeldung beiErfolg={() => setAngemeldet(true)} />;
}
