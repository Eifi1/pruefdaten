import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@eifi1/ui-kit";
import { lazy, Suspense, useState, type FormEvent } from "react";

import { hole, merkeKennwort, type Schemas } from "../api/client";

// Nur in der Entwicklung, im Bau fällt der Teil ganz weg
const Personenwahl = import.meta.env.DEV ? lazy(() => import("../teile/Personenwahl")) : null;

/** Anmeldung mit dem Kennwort einer Person. Im Betrieb stünde hier das Firmenkonto. */
export function Anmeldung({ beiErfolg }: { beiErfolg: () => void }) {
  const [kennwort, setKennwort] = useState("");
  const [fehler, setFehler] = useState<string | null>(null);
  const [laeuft, setLaeuft] = useState(false);

  async function meldeAn(ereignis: FormEvent) {
    ereignis.preventDefault();
    setLaeuft(true);
    setFehler(null);
    try {
      await hole<Schemas["Ich"]>("/api/ich", undefined, kennwort);
      merkeKennwort(kennwort);
      beiErfolg();
    } catch (grund) {
      setFehler(grund instanceof Error && grund.message !== "Nicht angemeldet" ? grund.message : "Dieses Kennwort kennt die Schnittstelle nicht.");
    } finally {
      setLaeuft(false);
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center bg-page p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle as="h2">pruefdaten</CardTitle>
          <CardDescription>
            Messdateien von Prüfständen: Ablage, Buchführung und Kennwerte.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-4" onSubmit={meldeAn}>
            <Input
              label="Kennwort"
              type="password"
              autoComplete="current-password"
              autoFocus
              value={kennwort}
              onChange={(e) => setKennwort(e.target.value)}
              hint="In der lokalen Umgebung stehen die Kennwörter der vier Rollen in infra/lokal.env."
            />
            {fehler ? (
              <AlertBanner tone="danger" live>
                {fehler}
              </AlertBanner>
            ) : null}
            <Button type="submit" variant="accent" pending={laeuft} disabled={kennwort === ""}>
              Anmelden
            </Button>
          </form>
          {Personenwahl ? (
            <Suspense fallback={null}>
              <Personenwahl beiErfolg={beiErfolg} />
            </Suspense>
          ) : null}
        </CardContent>
      </Card>
    </main>
  );
}
