// Live-Aktualisierung: Die Schnittstelle meldet jede Änderung der Buchführung über
// /api/aenderungen. Dann liest die Oberfläche alles neu, was gerade zu sehen ist.
//
// Solange der Strom steht, fragen die Seiten nur noch selten nach, als Netz unter dem Strom.
// Bricht er ab, fragen sie wieder so oft wie vorher.
import { type EventStreamState, type StreamEvent, useEventStream } from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";

import { hatZugang, mitZugang } from "./client";

export type LiveZustand = EventStreamState;

/** Was eine Meldung betrifft. Speicher und FE-Rechnungen melden sich oft und betreffen nur
 *  wenige Abfragen, darum lesen sie nicht alles neu. */
export type Bereich = "alles" | "speicher" | "fe";

const BEREICH: Record<string, Bereich> = {
  lebenszeichen: "speicher",
  meldungen: "speicher",
  // Jede Iteration des Solvers ist eine Meldung, bei kleinen Modellen mehrere je Sekunde
  fe_rechnung: "fe",
  fe_iteration: "fe",
  fe_inkrement: "fe",
  fe_zustand: "fe",
  fe_feld: "fe",
};

export function bereichVon(event: Pick<StreamEvent, "event" | "data">): Bereich {
  return event.event === "aenderung" ? (BEREICH[tabelle(event.data) ?? ""] ?? "alles") : "alles";
}

function tabelle(data: string): string | undefined {
  try {
    return (JSON.parse(data) as { tabelle?: string }).tabelle;
  } catch {
    return undefined;
  }
}

/** Die Abfragen, die zeigen, was der Messrechner meldet. */
export function zeigtSpeicher(weg: unknown): boolean {
  return (
    typeof weg === "string" &&
    (["/api/stand", "/api/ueberwachung", "/api/profillaeufe"].includes(weg) || weg.startsWith("/api/dateien"))
  );
}

export function zeigtFe(weg: unknown): boolean {
  return typeof weg === "string" && weg.startsWith("/api/fe-rechnungen");
}

const ZEIGT: Record<Exclude<Bereich, "alles">, (weg: unknown) => boolean> = { speicher: zeigtSpeicher, fe: zeigtFe };

/** So oft fragt eine Seite nach, solange der Strom steht. */
export const NETZ_SEKUNDEN = 60;
/** Mehrere Meldungen kurz hintereinander lösen nur ein Neulesen aus. */
const BUENDELN_MS = 300;

let zustand: LiveZustand = "disconnected";
const zuhoerer = new Set<() => void>();

function setzeZustand(neu: LiveZustand): void {
  if (neu === zustand) return;
  zustand = neu;
  for (const melde of zuhoerer) melde();
}

/** Der Zustand des Stroms, für jede Komponente. */
export function useLiveZustand(): LiveZustand {
  return useSyncExternalStore(
    (melde) => {
      zuhoerer.add(melde);
      return () => zuhoerer.delete(melde);
    },
    () => zustand,
  );
}

/** Wie oft eine Abfrage nachfragt, die sonst alle `alleSekunden` neu liest. */
export function abstandMs(alleSekunden: number | undefined, live: boolean): number | false {
  if (!alleSekunden) return false;
  return (live ? Math.max(alleSekunden, NETZ_SEKUNDEN) : alleSekunden) * 1000;
}

/** Lebenszeichen kommen von jedem Messrechner bei jedem Durchlauf, in der Entwicklung alle
 *  paar Sekunden. Sie lösen darum höchstens so oft ein Neulesen aus, mit dem jüngsten Stand. */
export const SPEICHER_BUENDELN_MS = 5000;

type Uhr = { setze: (tun: () => void, ms: number) => unknown; loesche: (zeitgeber: unknown) => void };
const ECHTE_UHR: Uhr = {
  setze: (tun, ms) => setTimeout(tun, ms),
  loesche: (zeitgeber) => clearTimeout(zeitgeber as ReturnType<typeof setTimeout>),
};

/**
 * Bündelt Meldungen zu Neulesen: Änderungen der Buchführung und der FE-Rechnungen nach
 * BUENDELN_MS, Meldungen aus dem Speicher höchstens alle SPEICHER_BUENDELN_MS. Ein Neulesen
 * von allem nimmt mit, was für einen einzelnen Bereich aussteht.
 */
export function buendler(lies: (bereich: Bereich) => void, uhr: Uhr = ECHTE_UHR) {
  const offen = new Map<Bereich, unknown>();
  const schliesse = () => {
    for (const zeitgeber of offen.values()) uhr.loesche(zeitgeber);
    offen.clear();
  };
  return {
    melde(bereich: Bereich): void {
      if (offen.has("alles") || offen.has(bereich)) return;
      const tun = () => {
        if (bereich === "alles") schliesse();
        else offen.delete(bereich);
        lies(bereich);
      };
      offen.set(bereich, uhr.setze(tun, bereich === "speicher" ? SPEICHER_BUENDELN_MS : BUENDELN_MS));
    },
    schliesse,
  };
}

/**
 * Der Strom mit dem Zugang der Person. Immer dieselbe Funktion, sonst verbände der Strom bei
 * jedem Zeichnen neu.
 *
 * Nach einem 401 hört das Kit für immer auf. Das stimmt, wenn die Anmeldung vorbei ist. Liess
 * sich der Zugang nur gerade nicht erneuern, weil der Anmeldedienst nicht antwortet, gilt sie
 * noch: Dann ist es ein Fehler, und das Kit versucht es wieder.
 */
export const stromMitZugang: typeof fetch = async (ziel, wie) => {
  const antwort = await mitZugang(String(ziel), wie);
  if (antwort.status === 401 && hatZugang()) {
    void antwort.body?.cancel().catch(() => undefined);
    throw new Error("Der Zugang liess sich gerade nicht erneuern");
  }
  return antwort;
};

/** Hält den Strom offen, solange jemand angemeldet ist. Einmal im Rahmen der Anwendung. */
export function useLiveAktualisierung(an = true): LiveZustand {
  const zwischenspeicher = useQueryClient();
  const [buendel] = useState(() =>
    buendler((bereich) => {
      void zwischenspeicher.invalidateQueries(
        bereich === "alles" ? undefined : { predicate: (q) => ZEIGT[bereich](q.queryKey[0]) },
      );
    }),
  );

  const neuLesen = (event: StreamEvent) => {
    buendel.melde(bereichVon(event));
  };

  // «bereit» kommt nach jedem Verbinden: Was davor geschah, hat die Oberfläche nicht gehört.
  // «aenderung» kommt je geänderte Tabelle. Beides heisst: neu lesen. Ein Lebenszeichen oder
  // eine liegen gebliebene Messung betrifft nur, was den Stand der Messrechner zeigt, eine
  // Iteration nur die FE-Rechnungen.
  const stand = useEventStream(an ? "/api/aenderungen" : null, {
    // Hängt den Zugang an und erneuert ihn. Der Strom endet mit ihm und verbindet dann neu
    fetch: stromMitZugang,
    onEvent: neuLesen,
  });

  useEffect(() => {
    setzeZustand(stand);
  }, [stand]);
  useEffect(
    () => () => {
      buendel.schliesse();
      setzeZustand("disconnected");
    },
    [buendel],
  );

  return stand;
}
