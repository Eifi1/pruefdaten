const SCHLUESSEL = "pruefdaten-neu-geladen";
const SPERRE_MS = 10_000;

/**
 * Nach einem neuen Bau gibt es die Teile des alten nicht mehr. Wer die Oberfläche noch im
 * alten Stand offen hat und eine Seite öffnet, deren Teil noch nicht geladen ist, bekommt
 * die Oberfläche neu geladen statt einer leeren Seite.
 *
 * Höchstens einmal in zehn Sekunden: Fehlt ein Teil auch im neuen Bau, bleibt der Fehler
 * stehen, statt dass die Seite endlos neu lädt.
 */
export function ladeNeuNachNeuemBau(neuLaden: () => void = () => window.location.reload()): () => void {
  const beiFehlendemTeil = (ereignis: Event) => {
    if (!darfNeuLaden()) return;
    ereignis.preventDefault();
    neuLaden();
  };
  window.addEventListener("vite:preloadError", beiFehlendemTeil);
  return () => window.removeEventListener("vite:preloadError", beiFehlendemTeil);
}

function darfNeuLaden(): boolean {
  try {
    const zuletzt = Number(sessionStorage.getItem(SCHLUESSEL) ?? 0);
    if (Date.now() - zuletzt < SPERRE_MS) return false;
    sessionStorage.setItem(SCHLUESSEL, String(Date.now()));
    return true;
  } catch {
    return false; // ohne Speicher keine Sperre, also lieber nicht neu laden
  }
}
