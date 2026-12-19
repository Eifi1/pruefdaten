// Wie eine Version der Rechenvorschrift rechnet: ihr Quelltext, und wo darin welcher Kennwert
// entsteht. Ein Verweis von einem Kennwert öffnet die Seite gleich an der richtigen Stelle.
import { AlertBanner, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@eifi1/ui-kit";
import { useParams, useSearchParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { zeit } from "../format";
import { Code } from "../teile/Code";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Quelle = Schemas["Quelltext"];

function Inhalt({ q }: { q: Quelle }) {
  const [suche] = useSearchParams();
  const stelle = q.stellen.find((s) => s.kennwert === suche.get("kennwert"));
  const datei = stelle?.datei ?? suche.get("datei") ?? q.dateien[0]?.name ?? "";
  const text = q.dateien.find((d) => d.name === datei)?.inhalt ?? "";
  const unbekannt = suche.get("kennwert") !== null && stelle === undefined;

  const zeilen = (inhalt: string) => inhalt.replace(/\n$/, "").split("\n").length;

  return (
    <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
      <Card className="self-start">
        <CardHeader>
          <CardTitle as="h2">So wird gerechnet</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-6">
          <nav aria-label="Stellen im Quelltext">
            <ul className="flex flex-col gap-1 text-sm">
              {q.stellen.map((s) => (
                <li key={s.kennwert}>
                  <Verweis zu={`?kennwert=${s.kennwert}`}>
                    <span aria-current={s === stelle ? "location" : undefined} className={s === stelle ? "font-semibold" : undefined}>
                      {s.bezeichnung}
                    </span>
                  </Verweis>
                  <span className="text-muted">
                    {" "}
                    {s.datei}, Zeile {s.von}
                  </span>
                </li>
              ))}
            </ul>
          </nav>
          <nav aria-label="Dateien der Rechenvorschrift">
            <h3 className="mb-2 text-sm font-semibold text-primary">Dateien</h3>
            <ul className="flex flex-col gap-1 text-sm">
              {q.dateien.map((d) => (
                <li key={d.name}>
                  <Verweis zu={`?datei=${encodeURIComponent(d.name)}`}>
                    <span aria-current={d.name === datei ? "page" : undefined} className={d.name === datei ? "font-semibold" : undefined}>
                      {d.name}
                    </span>
                  </Verweis>
                  <span className="text-muted"> {zeilen(d.inhalt)} Zeilen</span>
                </li>
              ))}
            </ul>
          </nav>
        </CardContent>
      </Card>
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle as="h2" className="font-mono">
            {datei}
          </CardTitle>
          {stelle ? (
            <CardDescription>
              {stelle.bezeichnung}: {stelle.name}, Zeile {stelle.von} bis {stelle.bis}, hervorgehoben.
            </CardDescription>
          ) : null}
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {unbekannt ? (
            <AlertBanner tone="info" variant="inline">
              Diese Version rechnet «{suche.get("kennwert")}» noch nicht an einer eigenen Stelle.
            </AlertBanner>
          ) : null}
          <Code text={text} name={datei} hervor={stelle ? [stelle.von, stelle.bis] : undefined} />
        </CardContent>
      </Card>
    </div>
  );
}

export function Quelltext() {
  const { version = "" } = useParams();
  const quelle = useAbfrage<Quelle>(`/api/rechenvorschriften/${encodeURIComponent(version)}/quelltext`);
  return (
    <Seite
      titel={`Rechenvorschrift ${version}`}
      beschreibung={
        quelle.data?.herkunft === "abgelegt"
          ? `Der Quelltext, mit dem diese Version rechnet, festgehalten am ${zeit(quelle.data.abgelegt_am)} beim ersten Rechnen.`
          : quelle.data
            ? "Noch nicht festgehalten: Das geschieht beim nächsten Rechnen mit dieser Version. Bis dahin steht hier der installierte Quelltext."
            : undefined
      }
      aktionen={<Verweis zu="/rechenvorschriften">Alle Versionen</Verweis>}
    >
      <Geladen abfrage={quelle}>
        {(q) => (
          <>
            {q.weicht_ab ? (
              <AlertBanner tone="danger">
                Die installierte Fachlogik trägt dieselbe Version {q.version}, hat aber einen anderen Quelltext. Die
                Plattform rechnet mit ihr nicht, bis die Version erhöht ist (fachlogik/pyproject.toml).
              </AlertBanner>
            ) : null}
            <Inhalt q={q} />
          </>
        )}
      </Geladen>
    </Seite>
  );
}
