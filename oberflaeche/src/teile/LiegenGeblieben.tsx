// Vorläufige Dateien abgebrochener Läufe auf den Messrechnern: übergeben oder verwerfen.
import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage } from "../api/wege";
import { groesse, zeit } from "../format";

const ENTSCHEID: Record<string, string> = { uebergeben: "als abgebrochen übergeben", verwerfen: "verwerfen" };

export function LiegenGeblieben({ s }: { s: Schemas["Stand"] }) {
  const rolle = useRolle("pruefen");
  const entscheide = useAusloesen((inhalt: Schemas["Entscheid"]) =>
    anfrage("post", "/api/liegen-geblieben/entscheid", { inhalt }),
  );
  if (s.liegen_geblieben.length === 0) return null;
  return (
    <Card tone="warning">
      <CardHeader>
        <CardTitle as="h2">Liegen gebliebene Messungen</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="mb-3 text-sm">
          Diese vorläufigen Dateien haben sich seit über einem Tag nicht geändert, der Lauf ist vermutlich
          abgebrochen. Übergeben heisst: Die Datei kommt als abgebrochen in den Speicher, ohne Kennwerte.
          Verwerfen heisst: Der Messrechner löscht sie. Er führt den Entscheid bei seinem nächsten
          Durchlauf aus.
        </p>
        {entscheide.error ? <AlertBanner tone="danger">{entscheide.error.message}</AlertBanner> : null}
        <Table density="compact" aria-label="Liegen gebliebene vorläufige Dateien">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell numeric>Grösse</TableHeaderCell>
              <TableHeaderCell>Letzte Änderung</TableHeaderCell>
              <TableHeaderCell>Entscheid</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {s.liegen_geblieben.map((g) => (
              <TableRow key={`${g.pruefstand}/${g.datei}`}>
                <TableCell>{g.pruefstand}</TableCell>
                <TableCell>{g.datei}</TableCell>
                <TableCell numeric>{groesse(g.groesse_byte)}</TableCell>
                <TableCell>{zeit(g.letzte_aenderung)}</TableCell>
                <TableCell>
                  {g.entscheid ? (
                    <span>
                      {ENTSCHEID[g.entscheid] ?? g.entscheid}, entschieden von {g.entschieden_von}. Wartet auf
                      den Messrechner.
                    </span>
                  ) : (
                    <span className="flex flex-wrap gap-2">
                      {(["uebergeben", "verwerfen"] as const).map((entscheid) => (
                        <Button
                          key={entscheid}
                          variant="secondary"
                          size="sm"
                          pending={entscheide.isPending}
                          disabled={!rolle.darf}
                          disabledReason={rolle.grund}
                          onClick={() =>
                            entscheide.mutate({
                              pruefstand: g.pruefstand,
                              datei: g.datei,
                              letzte_aenderung: g.letzte_aenderung,
                              entscheid,
                            })
                          }
                        >
                          {entscheid === "uebergeben" ? "Als abgebrochen übergeben" : "Verwerfen"}
                        </Button>
                      ))}
                    </span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
