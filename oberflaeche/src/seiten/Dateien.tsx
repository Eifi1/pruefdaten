import {
  Button,
  Card,
  CardContent,
  MultiSelect,
  SearchField,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useSearchParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { ganz, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Status } from "../teile/Status";
import { Verweis } from "../teile/Verweis";
import { WegPunkte } from "../teile/Weg";

const JE_SEITE = 50;
const STATUSWAHL = [
  { value: "eingegangen", label: "eingegangen" },
  { value: "geprueft", label: "geprüft" },
  { value: "quarantaene", label: "Quarantäne" },
  { value: "abgebrochen", label: "abgebrochen" },
  { value: "fehlgeschlagen", label: "mit Fehler" },
  { value: "geloescht", label: "fehlt im Speicher" },
];

export function Dateien() {
  // Die Filter stehen in der Adresse: Eine gefilterte Liste lässt sich weitergeben
  const [suche, setSuche] = useSearchParams();
  const filter = {
    status: suche.getAll("status"),
    pruefstand: suche.getAll("pruefstand"),
    versuch_id: suche.get("versuch_id") ?? "",
    suche: suche.get("suche") ?? "",
  };
  const seite = Number(suche.get("seite") ?? "1");
  /** Setzt einen Filter. Eine Liste steht als wiederholter Parameter in der Adresse. */
  const setze = (name: string, wert: string | string[]) =>
    setSuche(
      (vorher) => {
        const neu = new URLSearchParams(vorher);
        neu.delete(name);
        for (const einer of Array.isArray(wert) ? wert : [wert]) if (einer) neu.append(name, einer);
        if (name !== "seite") neu.delete("seite");
        return neu;
      },
      { replace: true },
    );

  const pruefstaende = useAbfrage<Schemas["PruefstandAus"][]>("/api/pruefstaende");
  const liste = useAbfrage<Schemas["Dateiliste"]>(
    "/api/dateien",
    { ...filter, seite, je_seite: JE_SEITE },
    { alleSekunden: 10 },
  );

  return (
    <Seite titel="Dateien" beschreibung="Jede Messdatei, die im Speicher liegt, mit ihrem Stand in der Buchführung.">
      <Card>
        <CardContent className="flex flex-col gap-4 pt-6">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MultiSelect
              label="Status"
              placeholder="alle"
              itemLabel={(anzahl) => `${anzahl} gewählt`}
              options={STATUSWAHL}
              value={filter.status}
              onChange={(werte) => setze("status", werte)}
            />
            <MultiSelect
              label="Prüfstand"
              placeholder="alle"
              itemLabel={(anzahl) => `${anzahl} gewählt`}
              options={(pruefstaende.data ?? []).map((p) => ({ value: p.name, label: p.name }))}
              value={filter.pruefstand}
              onChange={(werte) => setze("pruefstand", werte)}
            />
            <div className="sm:col-span-2 sm:self-end">
              <SearchField
                aria-label="Im Schlüssel suchen"
                placeholder="Im Schlüssel suchen"
                value={filter.suche}
                onChange={(wert) => setze("suche", wert)}
              />
            </div>
          </div>
          {filter.versuch_id ? (
            <p className="text-sm">
              Nur Dateien eines Versuchs.{" "}
              <Button variant="link" size="sm" onClick={() => setze("versuch_id", "")}>
                Alle Versuche zeigen
              </Button>
            </p>
          ) : null}
          <Geladen abfrage={liste}>
            {(daten) => (
              <>
                <Table density="compact" hover aria-label="Messdateien">
                  <TableHead>
                    <TableRow>
                      <TableHeaderCell>Datei</TableHeaderCell>
                      <TableHeaderCell>Prüfstand</TableHeaderCell>
                      <TableHeaderCell>Versuch</TableHeaderCell>
                      <TableHeaderCell numeric>Lastzyklus</TableHeaderCell>
                      <TableHeaderCell>Weg</TableHeaderCell>
                      <TableHeaderCell>Status</TableHeaderCell>
                      <TableHeaderCell>Eingegangen</TableHeaderCell>
                    </TableRow>
                  </TableHead>
                  <TableBody empty="Keine Datei passt zu dieser Auswahl.">
                    {daten.zeilen.map((d) => (
                      <TableRow key={d.id} valign="middle">
                        <TableCell>
                          <Verweis zu={`/dateien/${d.id}`}>{d.name}</Verweis>
                        </TableCell>
                        <TableCell>{d.pruefstand}</TableCell>
                        <TableCell>
                          {d.versuch_id ? <Verweis zu={`/versuche/${d.versuch_id}`}>{d.versuch}</Verweis> : "–"}
                        </TableCell>
                        <TableCell numeric>{ganz(d.lastzyklus)}</TableCell>
                        <TableCell>
                          <WegPunkte z={d} />
                        </TableCell>
                        <TableCell>
                          <Status status={d.status} fehler={d.fehler} geloescht={d.geloescht} />
                        </TableCell>
                        <TableCell>{zeit(d.eingegangen_am)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <div className="flex items-center justify-between gap-3 text-sm text-muted">
                  <span>
                    {daten.gesamt === 0
                      ? "0 Dateien"
                      : `${ganz((seite - 1) * JE_SEITE + 1)} bis ${ganz((seite - 1) * JE_SEITE + daten.zeilen.length)} von ${ganz(daten.gesamt)}`}
                  </span>
                  <span className="flex gap-2">
                    <Button variant="secondary" size="sm" disabled={seite <= 1} onClick={() => setze("seite", String(seite - 1))}>
                      Zurück
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={seite * JE_SEITE >= daten.gesamt}
                      onClick={() => setze("seite", String(seite + 1))}
                    >
                      Weiter
                    </Button>
                  </span>
                </div>
              </>
            )}
          </Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
