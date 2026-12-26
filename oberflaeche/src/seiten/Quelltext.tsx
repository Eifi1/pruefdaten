// Wie eine Version der Rechenvorschrift rechnet: ihr Quelltext, und wo darin welcher Kennwert
// entsteht. Ein Verweis von einem Kennwert öffnet die Seite gleich an der richtigen Stelle.
// Neben eine andere Version gestellt, zeigt sie je Datei, was sich geändert hat.
import { AlertBanner, Card, CardContent, CardDescription, CardHeader, Chip, Select } from "@eifi1/ui-kit";
import { CodeBlock, CodeDiff } from "@eifi1/ui-kit/code";
import { useParams, useSearchParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Quelle = Schemas["Quelltext"];

const HOEHE = "36rem";

/** Ob a vor b kam: 1.9.0 vor 1.10.0. */
const frueher = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true }) < 0;

const zeilen = (inhalt: string) => inhalt.replace(/\n$/, "").split("\n").length;

function quelltext(version: string) {
  return lesen("/api/rechenvorschriften/{version}/quelltext", { pfad: { version } });
}

type Aenderung = "gleich" | "geändert" | "neu" | "entfällt";

function Inhalt({ q, andere }: { q: Quelle; andere: Quelle | undefined }) {
  const [suche, setSuche] = useSearchParams();
  const gegen = suche.get("gegen");
  /** Ein Verweis innerhalb der Seite, der einen gewählten Vergleich behält. */
  const hier = (angaben: Record<string, string>) => `?${new URLSearchParams({ ...angaben, ...(gegen ? { gegen } : {}) })}`;

  const stelle = q.stellen.find((s) => s.kennwert === suche.get("kennwert"));
  const datei = stelle?.datei ?? suche.get("datei") ?? q.dateien[0]?.name ?? "";
  const text = (quelle: Quelle | undefined, name: string) => quelle?.dateien.find((d) => d.name === name)?.inhalt;
  const unbekannt = suche.get("kennwert") !== null && stelle === undefined;

  // Beim Vergleich: alle Dateien beider Versionen, die ältere links im Titel
  const namen = andere ? [...new Set([...q.dateien.map((d) => d.name), ...andere.dateien.map((d) => d.name)])] : q.dateien.map((d) => d.name);
  const [alt, neu] = andere && frueher(andere.version, q.version) ? [andere, q] : [q, andere];
  const aenderung = (name: string): Aenderung | null => {
    if (!andere || !neu) return null;
    const vorher = text(alt, name);
    const nachher = text(neu, name);
    return vorher === undefined ? "neu" : nachher === undefined ? "entfällt" : vorher === nachher ? "gleich" : "geändert";
  };
  const geaendert = namen.filter((n) => aenderung(n) !== "gleich").length;

  return (
    <div className="grid gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <Card className="self-start">
        <CardContent className="flex flex-col gap-6 pt-6">
          <nav aria-label="So wird gerechnet">
            <h2 className="mb-2 text-base font-semibold text-primary">So wird gerechnet</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {q.stellen.map((s) => (
                <li key={s.kennwert}>
                  <Verweis zu={hier({ kennwert: s.kennwert })}>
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
            <h2 className="mb-2 text-base font-semibold text-primary">Dateien</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {namen.map((name) => {
                const wie = aenderung(name);
                const inhalt = text(q, name);
                return (
                  <li key={name} className="flex flex-wrap items-center gap-x-2">
                    <Verweis zu={hier({ datei: name })}>
                      <span aria-current={name === datei ? "page" : undefined} className={name === datei ? "font-semibold" : undefined}>
                        {name}
                      </span>
                    </Verweis>
                    {wie && wie !== "gleich" ? (
                      <Chip size="xs" tone="warning">
                        {wie}
                      </Chip>
                    ) : inhalt !== undefined ? (
                      <span className="text-muted">{zeilen(inhalt)} Zeilen</span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </nav>
        </CardContent>
      </Card>
      <Card className="min-w-0">
        <CardHeader className="flex flex-col gap-3">
          <VergleichWahl version={q.version} gegen={gegen} setze={(v) => setSuche(v ? { datei, gegen: v } : { datei }, { replace: true })} />
          {andere ? (
            <CardDescription>
              {geaendert === 0
                ? `Version ${alt.version} und ${neu?.version} haben denselben Quelltext.`
                : `${geaendert} von ${namen.length} Dateien unterscheiden sich zwischen Version ${alt.version} und ${neu?.version}.`}
            </CardDescription>
          ) : stelle ? (
            <CardDescription>
              {stelle.bezeichnung}: {stelle.name}, Zeile {stelle.von} bis {stelle.bis}, hervorgehoben.
            </CardDescription>
          ) : null}
          {unbekannt ? (
            <AlertBanner tone="info" variant="inline">
              Diese Version rechnet «{suche.get("kennwert")}» noch nicht an einer eigenen Stelle.
            </AlertBanner>
          ) : null}
        </CardHeader>
        <CardContent>
          {andere && neu ? (
            <CodeDiff
              key={`${datei}|${andere.version}`}
              before={text(alt, datei) ?? ""}
              after={text(neu, datei) ?? ""}
              language="python"
              title={`${datei}, ${alt.version} → ${neu.version}`}
              maxHeight={HOEHE}
            />
          ) : (
            <CodeBlock
              code={text(q, datei) ?? ""}
              language="python"
              title={datei}
              highlight={stelle ? [stelle.von, stelle.bis] : undefined}
              maxHeight={HOEHE}
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/** Welche andere Version daneben steht. Nur Versionen, deren Quelltext festgehalten ist. */
function VergleichWahl({ version, gegen, setze }: { version: string; gegen: string | null; setze: (v: string) => void }) {
  const alle = useAbfrage(lesen("/api/rechenvorschriften"));
  const andere = (alle.data?.versionen ?? []).filter((v) => v.quelltext && v.version !== version);
  return (
    <div className="max-w-xs">
      <Select
        label="Vergleichen mit"
        value={gegen ?? ""}
        onChange={(e) => setze(e.target.value)}
        hint={alle.data && andere.length === 0 ? "Es gibt keine andere Version mit festgehaltenem Quelltext." : undefined}
      >
        <option value="">kein Vergleich</option>
        {andere.map((v) => (
          <option key={v.version} value={v.version}>
            Version {v.version}
          </option>
        ))}
      </Select>
    </div>
  );
}

export function Quelltext() {
  const { version = "" } = useParams();
  const [suche] = useSearchParams();
  const gegen = suche.get("gegen");
  const quelle = useAbfrage(quelltext(version));
  const andere = useAbfrage(gegen ? quelltext(gegen) : null);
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
            {andere.error ? <AlertBanner tone="danger">{andere.error.message}</AlertBanner> : null}
            <Inhalt q={q} andere={gegen ? andere.data : undefined} />
          </>
        )}
      </Geladen>
    </Seite>
  );
}
