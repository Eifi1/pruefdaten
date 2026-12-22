import { Button } from "@eifi1/ui-kit";

import { merkeKennwort } from "../api/client";
import { merkePerson, rolleVon, usePersonen } from "../api/entwicklung";

/** Unter der Anmeldung: ohne Kennwort hinein, nur in der lokalen Entwicklung. */
export default function Personenwahl({ beiErfolg }: { beiErfolg: () => void }) {
  const personen = usePersonen();
  if (!personen) return null;
  return (
    <section className="mt-6 flex flex-col gap-2 border-t border-subtle pt-4" aria-label="Lokale Entwicklung">
      <p className="text-sm text-muted">Lokale Entwicklung, ohne Kennwort als:</p>
      {personen.map((p) => (
        <Button
          key={p.name}
          variant="secondary"
          size="sm"
          onClick={() => {
            merkeKennwort(p.kennwort);
            merkePerson(p);
            beiErfolg();
          }}
        >
          {p.name} · {rolleVon(p)}
        </Button>
      ))}
    </section>
  );
}
