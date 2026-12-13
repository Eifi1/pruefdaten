import { PageHeader } from "@eifi1/ui-kit";
import type { ReactNode } from "react";

/** Der Rahmen jeder Seite: Titel, ein Satz dazu, Knöpfe rechts, darunter der Inhalt. */
export function Seite({
  titel,
  beschreibung,
  aktionen,
  children,
}: {
  titel: ReactNode;
  beschreibung?: ReactNode;
  aktionen?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 p-4 md:p-6">
      <PageHeader title={titel} description={beschreibung} actions={aktionen} />
      {children}
    </div>
  );
}
