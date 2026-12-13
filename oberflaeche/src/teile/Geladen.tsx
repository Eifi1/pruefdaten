import { AlertBanner, Spinner } from "@eifi1/ui-kit";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

/** Zeigt den Inhalt, sobald die Abfrage Daten hat. Vorher: Laden oder die Fehlermeldung. */
export function Geladen<T>({
  abfrage,
  children,
}: {
  abfrage: UseQueryResult<T>;
  children: (daten: T) => ReactNode;
}) {
  if (abfrage.data !== undefined) return <>{children(abfrage.data)}</>;
  if (abfrage.error) {
    return (
      <AlertBanner tone="danger" live>
        {abfrage.error.message}
      </AlertBanner>
    );
  }
  return <Spinner label="Wird geladen" showLabel />;
}
