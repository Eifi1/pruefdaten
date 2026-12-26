// Reiter «Fassungen und Verlauf»: Lieferungen, Untersuchungen und Ereignisse einer Messdatei.
import {
  Button,
  Chip,
  CopyableValue,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { Check, Download, Minus } from "lucide-react";

import { ladeHerunter, type Schemas } from "../../api/client";
import { dauer, groesse, zeit } from "../../format";
import { original } from "./original";
import { statusWort } from "../statusWort";

type Detail = Schemas["Dateidetail"];

const ERGEBNIS: Record<string, string> = {
  geprueft: "geprüft",
  quarantaene: "Quarantäne",
  abgebrochen: "abgebrochen",
  ueberholt: "überholt, neue Fassung kam",
  fehler: "technischer Fehler",
};
const SCHRITT: Record<string, string> = {
  laden: "Laden",
  erkennen: "Erkennen",
  vereinheitlichen: "Vereinheitlichen",
  rechnen: "Rechnen",
  schreiben: "Schreiben",
};

function JaNein({ ja }: { ja: boolean }) {
  return ja ? (
    <Check className="inline size-4 text-success" aria-label="ja" />
  ) : (
    <Minus className="inline size-4 text-muted" aria-label="nein" />
  );
}

function Untersuchungen({ d }: { d: Detail }) {
  if (d.untersuchungen.length === 0) return null;
  return (
    <div>
      <h3 className="mb-2 font-semibold">Untersuchungen</h3>
      <Table density="compact" aria-label="Untersuchungen der Messdatei">
        <TableHead>
          <TableRow>
            <TableHeaderCell numeric>Fassung</TableHeaderCell>
            <TableHeaderCell>Version</TableHeaderCell>
            <TableHeaderCell>Begonnen</TableHeaderCell>
            <TableHeaderCell numeric>Dauer</TableHeaderCell>
            <TableHeaderCell>Ergebnis</TableHeaderCell>
            <TableHeaderCell>Angehalten beim</TableHeaderCell>
            <TableHeaderCell>Grund</TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {d.untersuchungen.toReversed().map((u, i) => (
            <TableRow key={i}>
              <TableCell numeric>{u.fassung}</TableCell>
              <TableCell>{u.version}</TableCell>
              <TableCell>{zeit(u.begonnen_am)}</TableCell>
              <TableCell numeric>
                {u.beendet_am
                  ? dauer(new Date(u.beendet_am).getTime() - new Date(u.begonnen_am).getTime())
                  : "läuft"}
              </TableCell>
              <TableCell>{u.ergebnis ? (ERGEBNIS[u.ergebnis] ?? u.ergebnis) : "–"}</TableCell>
              <TableCell>{u.schritt ? (SCHRITT[u.schritt] ?? u.schritt) : "–"}</TableCell>
              <TableCell>{u.grund ?? ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function Verlauf({ d }: { d: Detail }) {
  return (
    <div>
      <h3 className="mb-2 font-semibold">Verlauf</h3>
      <Table density="compact" aria-label="Ereignisse der Messdatei">
        <TableHead>
          <TableRow>
            <TableHeaderCell>Zeit</TableHeaderCell>
            <TableHeaderCell>Status</TableHeaderCell>
            <TableHeaderCell>Grund</TableHeaderCell>
            <TableHeaderCell>Ausgelöst von</TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {d.ereignisse.map((e, i) => (
            <TableRow key={i}>
              <TableCell>{zeit(e.zeit)}</TableCell>
              <TableCell>
                {e.status_alt && e.status_alt !== e.status_neu ? `${statusWort(e.status_alt)} → ` : ""}
                {statusWort(e.status_neu)}
              </TableCell>
              <TableCell>{e.grund}</TableCell>
              <TableCell>{e.wer}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

export function ReiterFassungen({ d }: { d: Detail }) {
  const lade = (nummer: number) => void ladeHerunter(original(d.id, nummer), d.name);
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h3 className="mb-2 font-semibold">Fassungen</h3>
        <Table density="compact" aria-label="Fassungen der Messdatei">
          <TableHead>
            <TableRow>
              <TableHeaderCell numeric>Fassung</TableHeaderCell>
              <TableHeaderCell>Eingegangen</TableHeaderCell>
              <TableHeaderCell numeric>Grösse</TableHeaderCell>
              <TableHeaderCell>SHA-256</TableHeaderCell>
              <TableHeaderCell align="center">Quittung</TableHeaderCell>
              <TableHeaderCell>Abgeholt</TableHeaderCell>
              <TableHeaderCell>Lokal gelöscht</TableHeaderCell>
              <TableHeaderCell align="center">Vorschau</TableHeaderCell>
              <TableHeaderCell>Gerechnet mit</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {d.fassungen_liste.map((f) => (
              <TableRow key={f.nummer} valign="middle">
                <TableCell numeric>
                  {f.nummer}{" "}
                  {f.gueltig ? (
                    <Chip size="xs" tone="success">
                      gültig
                    </Chip>
                  ) : null}
                </TableCell>
                <TableCell>{zeit(f.eingegangen_am)}</TableCell>
                <TableCell numeric>{groesse(f.groesse_byte)}</TableCell>
                <TableCell>
                  <CopyableValue value={f.sha256} overflow="middle" name="SHA-256" className="w-40" />
                </TableCell>
                <TableCell align="center">
                  <JaNein ja={f.quittiert} />
                </TableCell>
                <TableCell>{zeit(f.abgeholt_am)}</TableCell>
                <TableCell>{zeit(f.lokal_geloescht_am)}</TableCell>
                <TableCell align="center">
                  <JaNein ja={f.vorschau} />
                </TableCell>
                <TableCell>{f.versionen.join(", ") || "–"}</TableCell>
                <TableCell align="end">
                  <Button variant="ghost" size="sm" onClick={() => lade(f.nummer)}>
                    <Download className="size-4" aria-hidden="true" />
                    Original
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="mt-2 text-sm text-muted">
          Die Quittung erlaubt dem Messrechner, seine Kopie nach der Frist zu löschen. Eine Nachlieferung ist
          eine neue Fassung, die alte bleibt im Speicher.
        </p>
      </div>
      <Untersuchungen d={d} />
      <Verlauf d={d} />
    </div>
  );
}
