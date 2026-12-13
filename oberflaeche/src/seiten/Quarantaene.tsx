import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { zeit } from "../format";
import { Anstoss } from "../teile/Anstoss";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

function Liste({ status, grund }: { status: string; grund: (d: Schemas["Dateizeile"]) => string | null | undefined }) {
  const liste = useAbfrage<Schemas["Dateiliste"]>("/api/dateien", { status, je_seite: 200 }, { alleSekunden: 10 });
  return (
    <Geladen abfrage={liste}>
      {(daten) => (
        <Table density="compact" aria-label={`Dateien: ${status}`}>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Grund</TableHeaderCell>
              <TableHeaderCell>Eingegangen</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHead>
          <TableBody empty="Keine Datei.">
            {daten.zeilen.map((d) => (
              <TableRow key={d.id}>
                <TableCell>
                  <Verweis zu={`/dateien/${d.id}`}>{d.name}</Verweis>
                </TableCell>
                <TableCell>{d.pruefstand}</TableCell>
                <TableCell>{grund(d)}</TableCell>
                <TableCell>{zeit(d.eingegangen_am)}</TableCell>
                <TableCell align="end">
                  <Anstoss dateiId={d.id} klein />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Geladen>
  );
}

export function Quarantaene() {
  return (
    <Seite
      titel="Quarantäne"
      beschreibung="Dateien, die sich nicht auswerten liessen. Sie liegen sicher im Speicher und warten auf eine Klärung."
    >
      <Card>
        <CardHeader>
          <CardTitle as="h2">In der Quarantäne</CardTitle>
          <CardDescription>
            Der Grund liegt an der Datei: kein bekanntes Messprogramm, falscher Prüfstand, unbekannte
            Einheit. Nach einer neuen Regel oder einer Korrektur lässt sich die Datei erneut verarbeiten.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Liste status="quarantaene" grund={(d) => d.quarantaene_grund} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle as="h2">Mit technischem Fehler</CardTitle>
          <CardDescription>
            Der Grund liegt nicht an der Datei: Speicher oder Datenbank waren nicht erreichbar. Die
            Steuerung hat es dreimal wiederholt und wartet jetzt auf einen neuen Anstoss.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Liste status="fehlgeschlagen" grund={(d) => d.fehler} />
        </CardContent>
      </Card>
    </Seite>
  );
}
