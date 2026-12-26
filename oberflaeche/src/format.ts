// Wie Zahlen, Zeiten und Grössen in der Oberfläche geschrieben werden.
const ORT = "de-CH";

const ZEIT = new Intl.DateTimeFormat(ORT, { dateStyle: "short", timeStyle: "medium" });
const TAG = new Intl.DateTimeFormat(ORT, { dateStyle: "short" });

export function zeit(wert: string | null | undefined): string {
  return wert ? ZEIT.format(new Date(wert)) : "–";
}

export function tag(wert: string | null | undefined): string {
  return wert ? TAG.format(new Date(wert)) : "–";
}

/** Der heutige Tag dieses Rechners, wie die Schnittstelle ihn erwartet: 2026-12-22. */
export function heute(jetzt: Date = new Date()): string {
  const zwei = (n: number) => String(n).padStart(2, "0");
  return `${jetzt.getFullYear()}-${zwei(jetzt.getMonth() + 1)}-${zwei(jetzt.getDate())}`;
}

/** Eine Zahl mit so vielen geltenden Stellen, wie ein Kennwert sinnvoll trägt. */
export function zahl(wert: number | null | undefined, stellen = 4): string {
  if (wert === null || wert === undefined) return "–";
  if (wert === 0) return "0";
  const betrag = Math.abs(wert);
  if (betrag >= 10 ** stellen) return Math.round(wert).toLocaleString(ORT);
  // Sehr kleine Werte, etwa der Mittelwert einer Schwingung um null, als Zehnerpotenz
  if (betrag < 1e-4) return wert.toExponential(Math.min(stellen, 3) - 1);
  return wert.toLocaleString(ORT, { maximumSignificantDigits: stellen });
}

export function ganz(wert: number | null | undefined): string {
  return wert === null || wert === undefined ? "–" : wert.toLocaleString(ORT);
}

export function groesse(byte: number): string {
  const stufen = ["B", "kB", "MB", "GB", "TB"];
  let wert = byte;
  let stufe = 0;
  while (wert >= 1000 && stufe < stufen.length - 1) {
    wert /= 1000;
    stufe += 1;
  }
  return `${wert.toLocaleString(ORT, { maximumFractionDigits: wert < 10 && stufe > 0 ? 2 : 0 })} ${stufen[stufe]}`;
}

/** Wie lange etwas dauerte, grob: «40 s», «3 min», «5 h», «2 Tage». */
export function dauer(ms: number): string {
  const sekunden = Math.max(0, Math.round(ms / 1000));
  if (sekunden < 90) return `${sekunden} s`;
  if (sekunden < 5400) return `${Math.round(sekunden / 60)} min`;
  if (sekunden < 172800) return `${Math.round(sekunden / 3600)} h`;
  return `${Math.round(sekunden / 86400)} Tage`;
}

/** Wie lange etwas her ist, in Worten. */
export function vor(wert: string | null | undefined, jetzt: Date = new Date()): string {
  if (!wert) return "nie";
  const sekunden = Math.max(0, Math.round((jetzt.getTime() - new Date(wert).getTime()) / 1000));
  if (sekunden < 90) return `vor ${sekunden} s`;
  if (sekunden < 5400) return `vor ${Math.round(sekunden / 60)} min`;
  if (sekunden < 172800) return `vor ${Math.round(sekunden / 3600)} h`;
  return `vor ${Math.round(sekunden / 86400)} Tagen`;
}

export function kurzePruefsumme(sha256: string): string {
  return `${sha256.slice(0, 12)}…`;
}

/** Der Name einer Messdatei ohne die Ordner davor. */
export function dateiname(schluessel: string): string {
  return schluessel.slice(schluessel.lastIndexOf("/") + 1);
}
