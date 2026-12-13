// Wie ein Status der Buchführung in der Oberfläche heisst.
const WORT: Record<string, string> = {
  eingegangen: "eingegangen",
  geprueft: "geprüft",
  quarantaene: "Quarantäne",
  abgebrochen: "abgebrochen",
};

export function statusWort(status: string): string {
  return WORT[status] ?? status;
}
