import {
  Card,
  CardContent,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { ganz, tag } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

export function Versuche() {
  const versuche = useAbfrage<Schemas["VersuchZeile"][]>("/api/versuche", undefined, { alleSekunden: 30 });
  return (
    <Seite titel="Versuche" beschreibung="Jeder Dauerlauf mit seinen Lastzyklen. Ein Lastzyklus ist eine Messdatei.">
      <Card>
        <CardContent className="pt-6">
          <Geladen abfrage={versuche}>
            {(daten) => (
              <Table density="compact" hover aria-label="Versuche">
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Versuch</TableHeaderCell>
                    <TableHeaderCell>Prüfstand</TableHeaderCell>
                    <TableHeaderCell>Messprogramm</TableHeaderCell>
                    <TableHeaderCell>Auftrag</TableHeaderCell>
                    <TableHeaderCell>Projekt</TableHeaderCell>
                    <TableHeaderCell>Prüfling</TableHeaderCell>
                    <TableHeaderCell numeric>Lastzyklen</TableHeaderCell>
                    <TableHeaderCell numeric>geprüft</TableHeaderCell>
                    <TableHeaderCell>Zeitraum</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody empty="Noch kein Versuch.">
                  {daten.map((v) => (
                    <TableRow key={v.id}>
                      <TableCell>
                        <Verweis zu={`/versuche/${v.id}`}>{v.name}</Verweis>
                      </TableCell>
                      <TableCell>{v.pruefstand}</TableCell>
                      <TableCell>{v.messprogramm ?? "–"}</TableCell>
                      <TableCell>{v.auftrag ?? "–"}</TableCell>
                      <TableCell>{v.projekt ?? "–"}</TableCell>
                      <TableCell>{v.pruefling ?? "–"}</TableCell>
                      <TableCell numeric>{ganz(v.dateien)}</TableCell>
                      <TableCell numeric>{ganz(v.geprueft)}</TableCell>
                      <TableCell>
                        {tag(v.erster_start)} bis {tag(v.letzter_start)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
