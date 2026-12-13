import { Chip, type ChipTone } from "@eifi1/ui-kit";

import { statusWort } from "./statusWort";

const TON: Record<string, ChipTone> = {
  eingegangen: "info",
  geprueft: "success",
  quarantaene: "warning",
  abgebrochen: "neutral",
};

/** Der Status einer Datei. Fehler und Löschvermerk stehen daneben, sie ersetzen ihn nicht. */
export function Status({
  status,
  fehler,
  geloescht,
}: {
  status: string;
  fehler?: string | null;
  geloescht?: boolean;
}) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Chip tone={TON[status] ?? "neutral"} size="sm">
        {statusWort(status)}
      </Chip>
      {fehler ? (
        <Chip tone="danger" size="sm">
          Fehler
        </Chip>
      ) : null}
      {geloescht ? (
        <Chip tone="neutral" variant="outline" size="sm">
          fehlt im Speicher
        </Chip>
      ) : null}
    </span>
  );
}
