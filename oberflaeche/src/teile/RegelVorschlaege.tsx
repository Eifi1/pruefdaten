// Offene Vorschläge für Regeln: was sich ändert, wie sie die letzten Dateien lesen würden,
// freigeben oder verwerfen. Die Freigabe stösst die betroffenen Dateien neu an.
import {
  AlertBanner,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  Disclosure,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
  useConfirm,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { dateiname, zeit } from "../format";
import { Knopf } from "./Knopf";
import { grundregelVon, unterschiedeAusnahme, unterschiedeGrundregel } from "./regelentwurf";
import { Verweis } from "./Verweis";

type Fassung = Schemas["RegelFassung"];

/** Was ein Vorschlag gegenüber dem Geltenden ändert. */
export function aenderungenVon(v: Fassung, regeln: Schemas["Regeln"]): string[] {
  const programm = regeln.messprogramme.find((p) => p.name === v.messprogramm);
  if (v.grundregel) return unterschiedeGrundregel(programm ? grundregelVon(programm) : undefined, v.grundregel);
  const bisher = programm?.ausnahmen.find((a) => a.pruefstand === v.pruefstand);
  return unterschiedeAusnahme(bisher, v.ausnahme ?? { kanaele: {}, ohne: [], feste_einheiten: {} });
}

function Lesart({ l }: { l: Schemas["Lesart"] }) {
  if (l.fehler) return <span className="text-danger">{l.fehler}</span>;
  return (
    <span>
      {l.programm}
      {l.ohne_zuordnung.length ? <span className="text-muted">, ohne Zuordnung: {l.ohne_zuordnung.join(", ")}</span> : null}
    </span>
  );
}

function Signale({ vorher, nachher }: { vorher: string[]; nachher: string[] }) {
  const alle = [...new Set([...vorher, ...nachher])].sort();
  return (
    <span className="flex flex-wrap gap-1">
      {alle.map((s) => {
        const dazu = !vorher.includes(s);
        const weg = !nachher.includes(s);
        return (
          <Chip key={s} size="xs" tone={dazu ? "success" : weg ? "danger" : "neutral"} variant={dazu || weg ? "solid" : "outline"}>
            {dazu ? `+ ${s}` : weg ? `− ${s}` : s}
          </Chip>
        );
      })}
    </span>
  );
}

function Vorschau({ id }: { id: number }) {
  const vorschau = useAbfrage(lesen("/api/regeln/vorschlaege/{regel_id}/vorschau", { pfad: { regel_id: id } }));
  const v = vorschau.data;
  if (!v) return <p className="text-sm text-muted">Die Vorschau wird gelesen …</p>;
  const anders = v.dateien.filter((d) => d.aendert).length;
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm">
        {v.dateien.length === 0
          ? "Noch keine betroffene Datei mit festgehaltenem Aufbau."
          : `${anders} von ${v.dateien.length} Dateien würden anders gelesen.`}
        {v.ohne_aufbau > 0 ? ` ${v.ohne_aufbau} betroffene Dateien haben noch keinen Aufbau, ihn trägt der Abgleich nach.` : ""}
      </p>
      {v.dateien.length ? (
        <Table density="compact" aria-label="Vorschau an den letzten Dateien">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell>Bisher</TableHeaderCell>
              <TableHeaderCell>Mit dem Vorschlag</TableHeaderCell>
              <TableHeaderCell>Signale</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {v.dateien.map((d) => (
              <TableRow key={d.datei_id}>
                <TableCell>
                  <Verweis zu={`/dateien/${d.datei_id}`}>{dateiname(d.schluessel)}</Verweis>{" "}
                  {d.aendert ? (
                    <Chip size="xs" tone="warning">
                      anders
                    </Chip>
                  ) : null}
                </TableCell>
                <TableCell>
                  <Lesart l={d.vorher} />
                </TableCell>
                <TableCell>
                  <Lesart l={d.nachher} />
                </TableCell>
                <TableCell>
                  <Signale vorher={d.vorher.signale} nachher={d.nachher.signale} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}

function Vorschlag({ v, regeln, gilt }: { v: Fassung; regeln: Schemas["Regeln"]; gilt: (satz: string) => void }) {
  const fach = useRolle("fachverantwortung");
  const pruefen = useRolle("pruefen");
  const darfVerwerfen = fach.darf || pruefen.darf;
  const bestaetige = useConfirm();
  const [offen, setOffen] = useState(false);
  const pfad = { regel_id: v.id };
  const freigeben = useAusloesen(() =>
    anfrage("post", "/api/regeln/vorschlaege/{regel_id}/freigabe", { pfad, inhalt: {} }),
  );
  const verwerfen = useAusloesen(() => anfrage("post", "/api/regeln/vorschlaege/{regel_id}/verwerfen", { pfad }));
  const saetze = aenderungenVon(v, regeln);
  const wofuer = `${v.messprogramm}${v.pruefstand ? ` an ${v.pruefstand}` : ""}`;

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h3">
          {wofuer}: Vorschlag für Fassung {v.fassung}
        </CardTitle>
        <CardDescription>
          Von {v.vorgeschlagen_von}, {zeit(v.vorgeschlagen_am)}
          {v.bemerkung ? `. ${v.bemerkung}` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ul className="list-disc pl-5 text-sm" aria-label={`Was sich an ${wofuer} ändert`}>
          {saetze.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        <Disclosure title="Vorschau an den letzten Dateien" open={offen} onOpenChange={setOffen} variant="bare">
          {offen ? <Vorschau id={v.id} /> : null}
        </Disclosure>
        <div className="flex flex-wrap gap-2">
          <Knopf
            variant="accent"
            pending={freigeben.isPending}
            disabledReason={fach.grund}
            fehler={freigeben.error?.message}
            onClick={async () => {
              const ja = await bestaetige({
                title: `${wofuer}: Fassung ${v.fassung} freigeben?`,
                body: "Die Regel gilt ab sofort. Betroffene Dateien, auch die in der Quarantäne, gehen noch einmal durch die Untersuchung. Ihre Kennwerte werden neu gerechnet, die Freigabe der Rechenvorschrift bleibt.",
                confirmLabel: "Freigeben",
              });
              if (ja)
                freigeben.mutate(undefined, {
                  onSuccess: (f) =>
                    gilt(
                      `${wofuer}: Fassung ${v.fassung} gilt. ${
                        f.angestossen === 1 ? "Eine Datei geht" : `${f.angestossen} Dateien gehen`
                      } noch einmal durch die Untersuchung.`,
                    ),
                });
            }}
          >
            Freigeben
          </Knopf>
          <Knopf
            variant="secondary"
            pending={verwerfen.isPending}
            disabledReason={darfVerwerfen ? undefined : "Dafür braucht es die Rolle «pruefen» oder «fachverantwortung»"}
            fehler={verwerfen.error?.message}
            onClick={() => verwerfen.mutate()}
          >
            Verwerfen
          </Knopf>
        </div>
      </CardContent>
    </Card>
  );
}

export function RegelVorschlaege({ regeln }: { regeln: Schemas["Regeln"] }) {
  const [frei, setFrei] = useState<string | null>(null);
  if (regeln.vorschlaege.length === 0) return frei ? <AlertBanner tone="success">{frei}</AlertBanner> : null;
  return (
    <section aria-labelledby="vorschlaege" className="flex flex-col gap-3">
      <h2 id="vorschlaege" className="text-lg font-semibold text-primary">
        Offene Vorschläge
      </h2>
      {regeln.vorschlaege.map((v) => (
        <Vorschlag key={v.id} v={v} regeln={regeln} gilt={setFrei} />
      ))}
      {frei ? <AlertBanner tone="success">{frei}</AlertBanner> : null}
    </section>
  );
}
