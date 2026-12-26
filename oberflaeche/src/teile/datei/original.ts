import { lesen } from "../../api/wege";

/** Die Messdatei, wie sie geliefert wurde. Ohne Fassung die gültige. */
export function original(dateiId: number, fassung?: number) {
  return lesen("/api/dateien/{datei_id}/original", { pfad: { datei_id: dateiId }, suche: { fassung } });
}
