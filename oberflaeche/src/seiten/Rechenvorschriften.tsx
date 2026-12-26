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
import { anfrage, lesen } from "../api/wege";
import { ganz, zeit } from "../format";
import { Auswirkung } from "../teile/Auswirkung";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Daten = Schemas["Rechenvorschriften"];

const ART = { neu: "neu", geaendert: "geändert", entfallen: "entfällt" } as const;

function Geaendert({ liste, name }: { liste: Schemas["GeaenderteRechnung"][]; name: string }) {
  return (
    <ul className="flex flex-wrap gap-2" aria-label={name}>
      {liste.map((a) => (
        <li key={a.bezeichnung}>
          <Chip size="xs" tone={a.art === "neu" ? "info" : "warning"}>
            {a.bezeichnung}: {ART[a.art]}
          </Chip>
        </li>
      ))}
    </ul>
  );
}

/** Was sich mit jeder Version geändert hat, auch lange nach ihrer Freigabe. */
function Verlauf({ versionen }: { versionen: Daten["versionen"] }) {
  const spaetere = versionen.filter((v) => v.vorige);
  if (spaetere.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Was sich je Version geändert hat</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {spaetere.map((v) => (
          <div key={v.version} className="flex flex-col gap-2">
            <h3 className="font-semibold">
              {v.vorige} → {v.version}
            </h3>
            {!v.aenderungen ? (
              <p className="text-muted">Nicht festgehalten.</p>
            ) : v.aenderungen.length === 0 ? (
              <p className="text-muted">Alle Rechnungen sind gleich geblieben.</p>
            ) : (
              <Geaendert liste={v.aenderungen} name={`Geändert mit ${v.version}`} />
            )}
            {v.quelltext && versionen.some((a) => a.version === v.vorige && a.quelltext) ? (
              <p className="text-sm">
                <Verweis zu={`/rechenvorschriften/${encodeURIComponent(v.version)}?gegen=${encodeURIComponent(v.vorige ?? "")}`}>
                  Quelltext vergleichen
                </Verweis>
              </p>
            ) : null}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

/** Was die installierte Version anders rechnet als die freigegebene, und wen das betrifft. */
function Aenderungen({ daten }: { daten: Daten }) {
  if (!daten.aenderungen) {
    return <p>Was sich gegenüber der freigegebenen Version ändert, ist nicht festgehalten. Es werden alle Dateien nachgerechnet.</p>;
  }
  return (
    <div className="flex flex-col gap-2">
      <p>
        Betroffen: <strong>{ganz(daten.betroffen)} von {ganz(daten.geprueft)} Dateien</strong>, davon{" "}
        {ganz(daten.nicht_nachgerechnet)} noch nachzurechnen. Für die übrigen gelten die bisherigen Werte weiter.
      </p>
      {daten.aenderungen.length > 0 ? (
        <Geaendert liste={daten.aenderungen} name="Geänderte Rechnungen" />
      ) : (
        <p>Alle Rechnungen sind gleich geblieben.</p>
      )}
    </div>
  );
}

function Freigabe({ version, daten }: { version: string; daten: Daten }) {
  const [bemerkung, setBemerkung] = useState("");
  const rolle = useRolle("fachverantwortung");
  const freigabe = useAusloesen((v: string) =>
    anfrage("post", "/api/rechenvorschriften/{version}/freigabe", {
      pfad: { version: v },
      inhalt: { bemerkung: bemerkung || null },
    }),
  );
  return (
    <Card tone="warning">
      <CardHeader>
        <CardTitle as="h2">Version {version} freigeben</CardTitle>
        <CardDescription>
          Mit der Freigabe sieht das Labor die Kennwerte dieser Version. Betroffene ältere
          Dateien rechnet die Steuerung danach von selbst nach, bis dahin zeigen sie die Werte der vorigen Version.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Aenderungen daten={daten} />
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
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
        </div>
      </CardContent>
    </Card>
  );
}

export function Rechenvorschriften() {
  const daten = useAbfrage(lesen("/api/rechenvorschriften"), { alleSekunden: 10 });
  return (
    <Seite
      titel="Rechenvorschriften"
      beschreibung="Die Versionen der Fachlogik. Jeder Kennwert trägt die Version, mit der er gerechnet wurde."
    >
      <Geladen abfrage={daten}>
        {(d) => {
          const offen = d.versionen.filter((v) => v.installiert && !v.freigegeben_am && d.geprueft > 0);
          return (
            <>
              {d.nicht_nachgerechnet > 0 && offen.length === 0 ? (
                <AlertBanner tone="info">
                  {ganz(d.nicht_nachgerechnet)} von {ganz(d.geprueft)} geprüften Dateien sind mit der
                  installierten Version {d.installiert} noch nachzurechnen.
                </AlertBanner>
              ) : null}
              {offen.map((v) => (
                <Freigabe key={v.version} version={v.version} daten={d} />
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
                    Messdateien: so viele sind in ihrer gültigen Fassung mit dieser Version gerechnet. Dateien, die
                    eine neue Version nicht betrifft, behalten ihre bisherige. Die
                    Werte älterer Versionen bleiben erhalten und lassen sich an jeder Datei vergleichen. Den
                    Quelltext hält die Plattform beim ersten Rechnen mit einer Version fest.
                  </p>
                </CardContent>
              </Card>
              <Verlauf versionen={d.versionen} />
              <Card>
                <CardHeader>
                  <CardTitle as="h2">Eine Änderung durchspielen</CardTitle>
                  <CardDescription>
                    Was wäre nachzurechnen, wenn sich eine Rechnung ändert? Gezählt am jetzigen Bestand, ohne etwas zu
                    ändern. Der ganze Ablauf: <Verweis zu="/architektur/aendern">Eine Rechenvorschrift ändern</Verweis>.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Auswirkung />
                </CardContent>
              </Card>
            </>
          );
        }}
      </Geladen>
    </Seite>
  );
}
