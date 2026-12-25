// Wie der Stand einer Fassung heisst, und in welcher Farbe er steht.
import type { Schemas } from "../api/client";

type Stand = Schemas["PruefberichtAus"]["stand"];

/** Freigegeben, aber eine neuere Fassung ist es auch: Gültig ist die neuere. */
export const ABGELOEST = { wort: "abgelöst", ton: "neutral" } as const;

const STAND: Record<Stand, { wort: string; ton: "success" | "warning" | "neutral" }> = {
  entwurf: { wort: "Entwurf", ton: "warning" },
  freigegeben: { wort: "freigegeben", ton: "success" },
  ueberholt: { wort: "überholt", ton: "neutral" },
};

/** Eine freigegebene Fassung bleibt freigegeben, auch wenn sich die Daten seither änderten. */
export function standWort(stand: Stand, aktuell = true) {
  if (stand === "freigegeben" && !aktuell) return { wort: "freigegeben, Daten seither geändert", ton: "warning" as const };
  return STAND[stand];
}
