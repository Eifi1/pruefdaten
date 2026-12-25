import {
  applyPersistedContrast,
  applyPersistedTextSize,
  applyPersistedTheme,
  ConfirmProvider,
  formatLocaleOf,
  loadUiKitLabels,
  Toaster,
  UiKitProvider,
} from "@eifi1/ui-kit";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import "./app.css";
import { Anwendung } from "./Anwendung";
import { applyPalette, KONTRAST, SCHRIFT, THEMA } from "./erscheinung";
import { ladeNeuNachNeuemBau } from "./neuerBau";

const SPRACHE = "de-CH";

ladeNeuNachNeuemBau();

// Vor dem ersten Bild, damit die Seite nicht erst hell und dann dunkel erscheint
applyPalette(applyPersistedTheme(THEMA));
applyPersistedTextSize(SCHRIFT, { account: () => null });
applyPersistedContrast(KONTRAST, { account: () => null });

const zwischenspeicher = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 5_000, refetchOnWindowFocus: false } },
});

const worte = await loadUiKitLabels(SPRACHE);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <UiKitProvider labels={worte} locale={formatLocaleOf(SPRACHE)} appName="pruefdaten" timeZone="Europe/Zurich">
      <QueryClientProvider client={zwischenspeicher}>
        <BrowserRouter>
          <ConfirmProvider>
            <Anwendung />
          </ConfirmProvider>
        </BrowserRouter>
        <Toaster />
      </QueryClientProvider>
    </UiKitProvider>
  </StrictMode>,
);
