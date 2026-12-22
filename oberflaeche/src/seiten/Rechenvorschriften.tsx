import {
  AlertBanner,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { ganz, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Daten = Schemas["Rechenvorschriften"];

function Freigabe({ version }: { version: string }) {
  const [bemerkung, setBemerkung] = useState("");
  const rolle = useRolle("fachverantwortung");
  const freigabe = useAusloesen<Daten, string>(
    (v) => `/api/rechenvorschriften/${encodeURIComponent(v)}/freigabe`,
    () => ({ bemerkung: bemerkung || null }),
  );
  return (
    <Card tone="warning">
      <CardHeader>
        <CardTitle as="h2">Version {version} freigeben</CardTitle>
        <CardDescription>
          Mit der Freigabe sieht das Labor die Kennwerte dieser Version. Ältere Dateien rechnet die
          Steuerung danach von selbst nach, bis dahin zeigen sie die Werte der vorigen Version.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="grow">
          <Input
            label="Bemerkung zur Freigabe"
            value={bemerkung}
            onChange={(e) => setBemerkung(e.target.value)}
            placeholder="Was sich gegenüber der vorigen Version ändert"
          />
        </div>
        <Knopf
          variant="accent"
          pending={freigabe.isPending}
          disabled={!rolle.darf}
          disabledReason={rolle.grund}
          fehler={freigabe.error?.message}
          onClick={() => freigabe.mutate(version)}
        >
          Freigeben
        </Knopf>
      </CardContent>
    </Card>
  );
}

export function Rechenvorschriften() {
  const daten = useAbfrage<Daten>("/api/rechenvorschriften", undefined, { alleSekunden: 10 });
  return (
    <Seite
      titel="Rechenvorschriften"
      beschreibung="Die Versionen der Fachlogik. Jeder Kennwert trägt die Version, mit der er gerechnet wurde."
    >
      <Geladen abfrage={daten}>
        {(d) => {
          const offen = d.versionen.filter((v) => !v.freigegeben_am && v.dateien > 0);
          return (
            <>
              {d.nicht_nachgerechnet > 0 ? (
                <AlertBanner tone="info">
                  {ganz(d.nicht_nachgerechnet)} von {ganz(d.geprueft)} geprüften Dateien haben noch keine
                  Kennwerte der installierten Version {d.installiert}.
                </AlertBanner>
              ) : null}
              {offen.map((v) => (
                <Freigabe key={v.version} version={v.version} />
              ))}
              <Card>
                <CardContent className="pt-6">
                  <Table density="compact" aria-label="Versionen der Rechenvorschrift">
                    <TableHead>
                      <TableRow>
                        <TableHeaderCell>Version</TableHeaderCell>
                        <TableHeaderCell>Freigabe</TableHeaderCell>
                        <TableHeaderCell>Freigegeben von</TableHeaderCell>
                        <TableHeaderCell>Bemerkung</TableHeaderCell>
                        <TableHeaderCell numeric>Messdateien</TableHeaderCell>
                        <TableHeaderCell>Quelltext</TableHeaderCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {d.versionen.map((v) => (
                        <TableRow key={v.version}>
                          <TableCell>
                            {v.version}{" "}
                            {v.installiert ? (
                              <Chip size="xs" tone="info">
                                installiert
                              </Chip>
                            ) : null}
                          </TableCell>
                          <TableCell>
                            {v.freigegeben_am ? (
                              zeit(v.freigegeben_am)
                            ) : (
                              <Chip size="xs" tone="warning">
                                nicht freigegeben
                              </Chip>
                            )}
                          </TableCell>
                          <TableCell>{v.freigegeben_von ?? "–"}</TableCell>
                          <TableCell>{v.bemerkung ?? "–"}</TableCell>
                          <TableCell numeric>{ganz(v.dateien)}</TableCell>
                          <TableCell>
                            {v.quelltext ? (
                              <Verweis zu={`/rechenvorschriften/${encodeURIComponent(v.version)}`}>ansehen</Verweis>
                            ) : (
                              <span className="text-muted" title="Vor dem Festhalten des Quelltexts gerechnet">
                                –
                              </span>
                            )}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  <p className="mt-3 text-sm text-muted">
                    Messdateien: so viele sind in ihrer gültigen Fassung mit dieser Version gerechnet. Die
                    Werte älterer Versionen bleiben erhalten und lassen sich an jeder Datei vergleichen. Den
                    Quelltext hält die Plattform beim ersten Rechnen mit einer Version fest.
                  </p>
                </CardContent>
              </Card>
            </>
          );
        }}
      </Geladen>
    </Seite>
  );
}
