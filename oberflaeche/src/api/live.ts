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

/** Meldungen über den Speicher statt die Buchführung: Sie betreffen nur wenige Abfragen. */
const AUS_DEM_SPEICHER = new Set(["lebenszeichen", "meldungen"]);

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
    ["/api/stand", "/api/ueberwachung", "/api/profillaeufe"].includes(weg) ||
    (typeof weg === "string" && weg.startsWith("/api/dateien"))
  );
}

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
 * Bündelt Meldungen zu Neulesen: Änderungen der Buchführung nach BUENDELN_MS, Meldungen
 * aus dem Speicher höchstens alle SPEICHER_BUENDELN_MS. Ein Neulesen von allem nimmt ein
 * ausstehendes aus dem Speicher mit.
 */
export function buendler(lies: (nurSpeicher: boolean) => void, uhr: Uhr = ECHTE_UHR) {
  let alles: unknown;
  let speicher: unknown;
  return {
    melde(nurSpeicher: boolean): void {
      if (nurSpeicher) {
        if (alles !== undefined || speicher !== undefined) return;
        speicher = uhr.setze(() => {
          speicher = undefined;
          lies(true);
        }, SPEICHER_BUENDELN_MS);
        return;
      }
      if (alles !== undefined) return;
      alles = uhr.setze(() => {
        alles = undefined;
        if (speicher !== undefined) uhr.loesche(speicher);
        speicher = undefined;
        lies(false);
      }, BUENDELN_MS);
    },
    schliesse(): void {
      for (const zeitgeber of [alles, speicher]) if (zeitgeber !== undefined) uhr.loesche(zeitgeber);
      alles = speicher = undefined;
    },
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
    buendler((nurSpeicher) => {
      void zwischenspeicher.invalidateQueries(
        nurSpeicher ? { predicate: (q) => zeigtSpeicher(q.queryKey[0]) } : undefined,
      );
    }),
  );

  const neuLesen = (event: StreamEvent) => {
    buendel.melde(event.event === "aenderung" && AUS_DEM_SPEICHER.has(tabelle(event.data) ?? ""));
  };

  // «bereit» kommt nach jedem Verbinden: Was davor geschah, hat die Oberfläche nicht gehört.
  // «aenderung» kommt je geänderte Tabelle. Beides heisst: neu lesen. Ein Lebenszeichen oder
  // eine liegen gebliebene Messung betrifft nur, was den Stand der Messrechner zeigt.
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
