import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  DescriptionItem,
  DescriptionList,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { ganz, zahl } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";

function Messprogramm({ p }: { p: Schemas["Messprogramm"] }) {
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
                <TableCell>{k.signal}</TableCell>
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
      </CardContent>
    </Card>
  );
}

const SPALTEN = "grid gap-4 grid-cols-[repeat(auto-fit,minmax(min(100%,20rem),1fr))]";

export function Regeln() {
  const regeln = useAbfrage<Schemas["Regeln"]>("/api/regeln");
  return (
    <Seite
      titel="Regeln"
      beschreibung="Woran die Plattform ein Messprogramm erkennt und wie sie Kanäle, Einheiten und Klassen einheitlich macht. Die Regeln sind Daten und gelten so, wie sie installiert sind."
    >
      <Geladen abfrage={regeln}>
        {(r) => (
          <>
            {/* So viele Spalten, wie Karten von 20rem nebeneinander passen: Mit grosser Schrift
                werden es von selbst weniger, und keine Tabelle muss waagrecht rollen */}
            <div className={SPALTEN}>
              {r.messprogramme.map((p) => (
                <Messprogramm key={p.name} p={p} />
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
