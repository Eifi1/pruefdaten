import type { StatusKind } from "@eifi1/ui-kit";

/** Wie frisch das letzte Lebenszeichen eines Messrechners ist. */
export function kontakt(letzter: string | null | undefined, jetzt: Date): StatusKind {
  if (!letzter) return "inactive";
  const minuten = (jetzt.getTime() - new Date(letzter).getTime()) / 60_000;
  if (minuten <= 5) return "good";
  return minuten <= 60 ? "attention" : "problem";
}
