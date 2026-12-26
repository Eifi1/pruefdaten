import {
  AlertBanner,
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
  useConfirm,
} from "@eifi1/ui-kit";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { zeit } from "../format";
import { Anstoss } from "../teile/Anstoss";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

function Liste({ status, grund }: { status: string; grund: (d: Schemas["Dateizeile"]) => string | null | undefined }) {
  const liste = useAbfrage(lesen("/api/dateien", { suche: { status: [status], je_seite: 200 } }), { alleSekunden: 10 });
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
              <TableRow key={d.id} valign="middle">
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

/** Jede Datei der Quarantäne noch einmal verarbeiten, etwa nach einer neuen Regel. */
function AlleNeu() {
  const rolle = useRolle("pruefen");
  const bestaetige = useConfirm();
  const anstoss = useAusloesen(() => anfrage("post", "/api/quarantaene/anstoss"));
  return (
    <div className="flex flex-col items-start gap-2">
      <Knopf
        variant="secondary"
        pending={anstoss.isPending}
        disabled={!rolle.darf}
        disabledReason={rolle.grund}
        fehler={anstoss.error?.message}
        onClick={async () => {
          const ja = await bestaetige({
            title: "Die ganze Quarantäne neu verarbeiten?",
            body: "Jede Datei in der Quarantäne geht noch einmal durch die Untersuchung. Das lohnt sich nach einer neuen Regel oder einer Korrektur. Was weiterhin nicht passt, kommt wieder hierher.",
            confirmLabel: "Alle neu verarbeiten",
          });
          if (ja) anstoss.mutate();
        }}
      >
        Alle neu verarbeiten
      </Knopf>
      {anstoss.data ? (
        <AlertBanner tone="success" variant="inline">
          {anstoss.data.dateien.length === 1
            ? "Eine Datei geht noch einmal durch die Untersuchung."
            : `${anstoss.data.dateien.length} Dateien gehen noch einmal durch die Untersuchung.`}
        </AlertBanner>
      ) : null}
    </div>
  );
}

export function Quarantaene() {
  return (
    <Seite
      titel="Quarantäne"
      beschreibung="Dateien, die sich nicht auswerten liessen. Sie liegen sicher im Speicher und warten auf eine Klärung."
      aktionen={<AlleNeu />}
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
