import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@eifi1/ui-kit";
import { useMutation } from "@tanstack/react-query";

import { type LokalePerson, meldeAnMitDienst, rolleVon, type Wie } from "../api/anmeldung";
import { Knopf } from "../teile/Knopf";

/** Weiter zum Anmeldedienst, in der lokalen Entwicklung die Wahl einer erfundenen Person. */
export function Anmeldung({
  wie,
  fehler,
  beiPerson,
  nochmals,
}: {
  /** Fehlt, wenn die Schnittstelle nicht antwortet */
  wie: Wie | undefined;
  fehler: string | undefined;
  beiPerson: (p: LokalePerson) => void;
  nochmals: () => void;
}) {
  const weiter = useMutation({ mutationFn: meldeAnMitDienst });
  return (
    <main className="flex min-h-dvh items-center justify-center bg-page p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle as="h2">pruefdaten</CardTitle>
          <CardDescription>Messdateien von Prüfständen: Ablage, Buchführung und Kennwerte.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {fehler ? (
            <AlertBanner tone="danger" live>
              {fehler}
            </AlertBanner>
          ) : null}
          {wie === undefined ? (
            <Button variant="secondary" onClick={nochmals}>
              Noch einmal versuchen
            </Button>
          ) : wie.art === "oidc" ? (
            <Knopf
              variant="accent"
              pending={weiter.isPending}
              fehler={weiter.error ? `Der Anmeldedienst antwortet nicht: ${weiter.error.message}` : undefined}
              onClick={() => weiter.mutate()}
            >
              Anmelden
            </Knopf>
          ) : (
            <>
              <p className="text-sm text-muted">
                {wie.personen.length > 0
                  ? "Lokale Entwicklung, ohne Anmeldung als:"
                  : "Lokale Entwicklung: Die erfundenen Personen gibt es nur auf dem Rechner, auf dem sie läuft."}
              </p>
              {wie.personen.map((p) => (
                <Button key={p.name} variant="secondary" size="sm" onClick={() => beiPerson(p)}>
                  {p.name} · {rolleVon(p)}
                </Button>
              ))}
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
