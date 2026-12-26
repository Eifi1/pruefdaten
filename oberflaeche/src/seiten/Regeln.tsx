import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  DescriptionItem,
  DescriptionList,
  Chip,
  Disclosure,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useState } from "react";

import { useAbfrage, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { ganz, zahl, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { type Bearbeitung, RegelEditor } from "../teile/RegelEditor";
import { unterschiedeAusnahme } from "../teile/regelentwurf";
import { RegelVorschlaege } from "../teile/RegelVorschlaege";
import { Seite } from "../teile/Seite";

function Fassungen({ messprogramm, pruefstand }: { messprogramm: string; pruefstand?: string }) {
  const fassungen = useAbfrage(lesen("/api/regeln/fassungen", { suche: { messprogramm, pruefstand } }));
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {(fassungen.data ?? []).map((f) => (
        <li key={f.id}>
          Fassung {f.fassung}: {STAND[f.stand]}
          <span className="text-muted">
            {f.freigegeben_am ? `, freigegeben von ${f.freigegeben_von} am ${zeit(f.freigegeben_am)}` : `, vorgeschlagen von ${f.vorgeschlagen_von} am ${zeit(f.vorgeschlagen_am)}`}
            {f.bemerkung ? `. ${f.bemerkung}` : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}

const STAND: Record<Schemas["RegelFassung"]["stand"], string> = {
  vorschlag: "Vorschlag",
  freigegeben: "gilt",
  abgeloest: "abgelöst",
  verworfen: "verworfen",
};

function Herkunft({ h }: { h: Schemas["Fassungsangaben"] }) {
  return (
    <>
      Fassung {h.fassung}
      {h.freigegeben_am ? `, freigegeben von ${h.freigegeben_von} am ${zeit(h.freigegeben_am)}` : ""}
      {h.bemerkung ? `. ${h.bemerkung}` : ""}
    </>
  );
}

function Messprogramm({ p, bearbeite }: { p: Schemas["Messprogramm"]; bearbeite: (b: Bearbeitung) => void }) {
  const darf = useVorschlagen();
  const [verlauf, setVerlauf] = useState(false);
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">{p.name}</CardTitle>
        <CardDescription>
          Erkannt an der Gruppe «{p.gruppe}» mit den Pflichtkanälen.{" "}
          {p.einheit_steht_in
            ? `Die Einheit steht am Kanal in der Eigenschaft «${p.einheit_steht_in}».`
            : "Das Programm nennt keine Einheiten, es gelten die des Verzeichnisses."}
        </CardDescription>
        <p className="text-xs text-muted">
          <Herkunft h={p.herkunft} />
        </p>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Table density="compact" aria-label={`Kanäle von ${p.name}`}>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Kanal in der Datei</TableHeaderCell>
              <TableHeaderCell>Signal</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {p.kanaele.map((k) => (
              <TableRow key={k.kanal}>
                <TableCell>
                  <code>{k.kanal}</code>{" "}
                  {k.pflicht ? (
                    <Chip size="xs" tone="info">
                      Pflicht
                    </Chip>
                  ) : null}
                </TableCell>
                <TableCell>
                  {k.signal}
                  {k.feste_einheit ? <span className="text-muted">, immer in {k.feste_einheit}</span> : null}
                </TableCell>
              </TableRow>
            ))}
            {p.ohne.map((kanal) => (
              <TableRow key={kanal}>
                <TableCell>
                  <code>{kanal}</code>
                </TableCell>
                <TableCell className="text-muted">nicht verwendet</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Table density="compact" aria-label={`Stammdaten von ${p.name}`}>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Eigenschaft im Dateikopf</TableHeaderCell>
              <TableHeaderCell>Bedeutung</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {Object.entries(p.stammdaten).map(([bedeutung, eigenschaft]) => (
              <TableRow key={bedeutung}>
                <TableCell>
                  <code>{eigenschaft}</code>
                </TableCell>
                <TableCell>{bedeutung.replace("_id", "")}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {p.ausnahmen.length ? (
          <section aria-label={`Ausnahmen von ${p.name}`} className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold text-primary">Ausnahmen</h3>
            {p.ausnahmen.map((a) => (
              <div key={a.pruefstand} className="rounded-control border border-subtle p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">{a.pruefstand}</span>
                  <Button size="sm" variant="ghost" disabledReason={darf.grund} onClick={() => bearbeite({ art: "ausnahme", programm: p, pruefstand: a.pruefstand })}>
                    Ändern
                  </Button>
                </div>
                <ul className="list-disc pl-5">
                  {unterschiedeAusnahme({ kanaele: {}, ohne: [], feste_einheiten: {} }, a).map((satz) => (
                    <li key={satz}>{satz}</li>
                  ))}
                </ul>
                <p className="text-xs text-muted">
                  <Herkunft h={a.herkunft} />
                </p>
              </div>
            ))}
          </section>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" disabledReason={darf.grund} onClick={() => bearbeite({ art: "grundregel", vorlage: p })}>
            Ändern
          </Button>
          <Button size="sm" variant="secondary" disabledReason={darf.grund} onClick={() => bearbeite({ art: "ausnahme", programm: p })}>
            Ausnahme für einen Prüfstand
          </Button>
        </div>
        <Disclosure title="Fassungen" open={verlauf} onOpenChange={setVerlauf} variant="bare">
          {verlauf ? <Fassungen messprogramm={p.name} /> : null}
        </Disclosure>
      </CardContent>
    </Card>
  );
}

/** Vorschlagen dürfen Prüfen und Fachverantwortung. */
function useVorschlagen() {
  const pruefen = useRolle("pruefen");
  const fach = useRolle("fachverantwortung");
  const darf = pruefen.darf || fach.darf;
  return { darf, grund: darf ? undefined : "Dafür braucht es die Rolle «pruefen» oder «fachverantwortung»" };
}

/** Was in den jüngsten Dateien keine Regel kennt: Kanäle und ganze Gruppen. */
function OhneZuordnung({ r, bearbeite }: { r: Schemas["Regeln"]; bearbeite: (b: Bearbeitung) => void }) {
  const darf = useVorschlagen();
  if (r.ohne_zuordnung.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Was keine Regel kennt</CardTitle>
        <CardDescription>
          Aus den jüngsten Dateien. Ein Kanal ohne Zuordnung wird nicht ausgewertet, eine Gruppe ohne Regel bringt die Datei in die Quarantäne.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Was keine Regel kennt">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Messprogramm</TableHeaderCell>
              <TableHeaderCell>In der Datei</TableHeaderCell>
              <TableHeaderCell>Prüfstände</TableHeaderCell>
              <TableHeaderCell numeric>Dateien</TableHeaderCell>
              <TableHeaderCell>
                <span className="sr-only">Vorschlagen</span>
              </TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {r.ohne_zuordnung.map((f) => {
              const programm = r.messprogramme.find((p) => p.name === f.messprogramm);
              return (
                <TableRow key={`${f.messprogramm}/${f.gruppe}/${f.kanal}`}>
                  <TableCell>{f.messprogramm ?? <span className="text-muted">keine Regel</span>}</TableCell>
                  <TableCell>
                    {f.kanal ? (
                      <>
                        Kanal <code>{f.kanal}</code> in «{f.gruppe}»
                      </>
                    ) : (
                      <>
                        Gruppe «{f.gruppe}» mit {f.kanaele.map((k) => <code key={k} className="mr-1">{k}</code>)}
                      </>
                    )}
                  </TableCell>
                  <TableCell>{f.pruefstaende.join(", ")}</TableCell>
                  <TableCell numeric>{ganz(f.dateien)}</TableCell>
                  <TableCell>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabledReason={darf.grund}
                      onClick={() =>
                        programm
                          ? bearbeite({ art: "grundregel", vorlage: programm })
                          : bearbeite({ art: "grundregel", gruppe: f.gruppe, kanaele: f.kanaele })
                      }
                    >
                      {programm ? "Zuordnen" : "Regel vorschlagen"}
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

const SPALTEN = "grid gap-4 grid-cols-[repeat(auto-fit,minmax(min(100%,20rem),1fr))]";

export function Regeln() {
  const regeln = useAbfrage(lesen("/api/regeln"));
  const darf = useVorschlagen();
  const [bearbeitung, setBearbeitung] = useState<Bearbeitung | null>(null);
  return (
    <Seite
      titel="Regeln"
      beschreibung="Woran die Plattform ein Messprogramm erkennt und wie sie Kanäle, Einheiten und Klassen einheitlich macht. Eine geänderte Regel ist zuerst ein Vorschlag. Gelten tut sie nach der Freigabe, dann werden die betroffenen Dateien neu untersucht."
      aktionen={
        <Button variant="secondary" disabledReason={darf.grund} onClick={() => setBearbeitung({ art: "grundregel" })}>
          Neues Messprogramm
        </Button>
      }
    >
      <Geladen abfrage={regeln}>
        {(r) => (
          <>
            {bearbeitung ? <RegelEditor bearbeitung={bearbeitung} regeln={r} onClose={() => setBearbeitung(null)} /> : null}
            <OhneZuordnung r={r} bearbeite={setBearbeitung} />
            <RegelVorschlaege regeln={r} />
            {/* So viele Spalten, wie Karten von 20rem nebeneinander passen: Mit grosser Schrift
                werden es von selbst weniger, und keine Tabelle muss waagrecht rollen */}
            <div className={SPALTEN}>
              {r.messprogramme.map((p) => (
                <Messprogramm key={p.name} p={p} bearbeite={setBearbeitung} />
              ))}
            </div>
            <div className={SPALTEN}>
              <Card>
                <CardHeader>
                  <CardTitle as="h2">Signale</CardTitle>
                  <CardDescription>Je Messgrösse gilt in der Datenbank eine Einheit.</CardDescription>
                </CardHeader>
                <CardContent>
                  <Table density="compact" aria-label="Signale des Verzeichnisses">
                    <TableHead>
                      <TableRow>
                        <TableHeaderCell>Signal</TableHeaderCell>
                        <TableHeaderCell>Messgrösse</TableHeaderCell>
                        <TableHeaderCell>Einheit</TableHeaderCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {r.signale.map((s) => (
                        <TableRow key={s.signal}>
                          <TableCell>
                            {s.signal}{" "}
                            {s.art === "berechnet" ? (
                              <Chip size="xs" tone="neutral" variant="outline">
                                berechnet
                              </Chip>
                            ) : null}
                          </TableCell>
                          <TableCell>{s.messgroesse}</TableCell>
                          <TableCell>{s.einheit}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle as="h2">Umrechnungen</CardTitle>
                  <CardDescription>
                    Wert in der Datei mal Faktor plus Versatz. Eine Einheit, die hier fehlt, führt in die
                    Quarantäne.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Table density="compact" aria-label="Umrechnungen der Einheiten">
                    <TableHead>
                      <TableRow>
                        <TableHeaderCell>Messgrösse</TableHeaderCell>
                        <TableHeaderCell>Einheit</TableHeaderCell>
                        <TableHeaderCell numeric>Faktor</TableHeaderCell>
                        <TableHeaderCell numeric>Versatz</TableHeaderCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {r.umrechnungen.map((u) => (
                        <TableRow key={`${u.messgroesse}/${u.einheit}`}>
                          <TableCell>{u.messgroesse}</TableCell>
                          <TableCell>{u.einheit}</TableCell>
                          <TableCell numeric>{zahl(u.faktor, 6)}</TableCell>
                          <TableCell numeric>{zahl(u.versatz, 6)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle as="h2">Klassen für das Kollektiv</CardTitle>
                  <CardDescription>
                    Die Grenzen sind fest. Neue Grenzen sind eine neue Fassung, sonst liessen sich Kollektive
                    nicht addieren.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {/* Ein bis zwei Klassierungen mit je fünf Angaben: untereinander statt einer
                      breiten Tabelle, die im schmalen Drittel waagrecht rollen müsste */}
                  <div className="flex flex-col gap-5">
                    {r.klassierungen.map((k) => (
                      <section key={`${k.messgroesse}/${k.fassung}`} aria-label={`${k.messgroesse}, Fassung ${k.fassung}`}>
                        <h3 className="mb-2 text-sm font-semibold text-primary">
                          {k.messgroesse}, Fassung {k.fassung}
                        </h3>
                        <DescriptionList columns={2} numeric>
                          <DescriptionItem term="Klassenbreite">
                            {zahl(k.klassenbreite, 6)} {k.einheit}
                          </DescriptionItem>
                          <DescriptionItem term="Bereich" hint="Mitten der äussersten Klassen. Die Klassen liegen mittig auf Vielfachen der Klassenbreite.">
                            ±{zahl(k.groesster_betrag, 6)} {k.einheit}
                          </DescriptionItem>
                          <DescriptionItem term="Klassen">
                            {ganz(2 * Math.round(k.groesster_betrag / k.klassenbreite) + 1)}
                          </DescriptionItem>
                          <DescriptionItem term="Hysterese" hint="Kleinere Ausschläge zählen nicht als Schwingspiel">
                            {zahl(k.hysterese, 6)} {k.einheit}
                          </DescriptionItem>
                        </DescriptionList>
                      </section>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </Geladen>
    </Seite>
  );
}
