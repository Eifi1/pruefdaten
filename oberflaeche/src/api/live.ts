// Live-Aktualisierung: Die Schnittstelle meldet jede Änderung der Buchführung über
// /api/aenderungen. Dann liest die Oberfläche alles neu, was gerade zu sehen ist.
//
// Solange der Strom steht, fragen die Seiten nur noch selten nach, als Netz unter dem Strom.
// Bricht er ab, fragen sie wieder so oft wie vorher.
import { type EventStreamState, type StreamEvent, useEventStream } from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useSyncExternalStore } from "react";

import { kennwort, meldeAb } from "./client";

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

/** Hält den Strom offen, solange jemand angemeldet ist. Einmal im Rahmen der Anwendung. */
export function useLiveAktualisierung(): LiveZustand {
  const zwischenspeicher = useQueryClient();
  const gebuendelt = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  // Was seit dem letzten Neulesen gemeldet wurde: «alles» oder nur Dinge aus dem Speicher
  const gemeldet = useRef<"alles" | "speicher" | undefined>(undefined);

  const neuLesen = (event: StreamEvent) => {
    const nurSpeicher = event.event === "aenderung" && AUS_DEM_SPEICHER.has(tabelle(event.data) ?? "");
    if (!nurSpeicher || gemeldet.current === undefined) gemeldet.current = nurSpeicher ? "speicher" : "alles";
    if (gebuendelt.current !== undefined) return;
    gebuendelt.current = setTimeout(() => {
      const was = gemeldet.current;
      gebuendelt.current = undefined;
      gemeldet.current = undefined;
      void zwischenspeicher.invalidateQueries(
        was === "speicher" ? { predicate: (q) => zeigtSpeicher(q.queryKey[0]) } : undefined,
      );
    }, BUENDELN_MS);
  };

  // «bereit» kommt nach jedem Verbinden: Was davor geschah, hat die Oberfläche nicht gehört.
  // «aenderung» kommt je geänderte Tabelle. Beides heisst: neu lesen. Ein Lebenszeichen oder
  // eine liegen gebliebene Messung betrifft nur, was den Stand der Messrechner zeigt.
  const stand = useEventStream("/api/aenderungen", {
    headers: (): Record<string, string> => {
      const zugang = kennwort();
      return zugang ? { Authorization: `Bearer ${zugang}` } : {};
    },
    onEvent: neuLesen,
    onUnauthorized: meldeAb,
  });

  useEffect(() => {
    setzeZustand(stand);
  }, [stand]);
  useEffect(
    () => () => {
      clearTimeout(gebuendelt.current);
      setzeZustand("disconnected");
    },
    [],
  );

  return stand;
}
