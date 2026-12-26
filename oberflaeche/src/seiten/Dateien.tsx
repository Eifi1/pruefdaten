import { Button, Card, CardContent, DataTable, type DataTableColumn, MultiSelect, SearchField } from "@eifi1/ui-kit";
import { useSearchParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { ganz, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Status } from "../teile/Status";
import { Verweis } from "../teile/Verweis";
import { WegPunkte } from "../teile/Weg";

const JE_SEITE = 50;

type Zeile = Schemas["Dateizeile"];

const SPALTEN: DataTableColumn<Zeile>[] = [
  { key: "datei", header: "Datei", mobile: "primary", cell: (d) => <Verweis zu={`/dateien/${d.id}`}>{d.name}</Verweis> },
  // Auf dem Telefon nicht: Prüfstand und Lastzyklus stehen schon im Namen der Datei
  { key: "pruefstand", header: "Prüfstand", mobile: "hidden", cell: (d) => d.pruefstand },
  {
    key: "versuch",
    header: "Versuch",
    cell: (d) => (d.versuch_id ? <Verweis zu={`/versuche/${d.versuch_id}`}>{d.versuch}</Verweis> : "–"),
  },
  {
    key: "lastzyklus",
    header: "Lastzyklus",
    mobile: "hidden",
    className: "text-right tabular-nums",
    headClassName: "text-right",
    cell: (d) => ganz(d.lastzyklus),
  },
  { key: "weg", header: "Weg", cell: (d) => <WegPunkte z={d} /> },
  { key: "status", header: "Status", role: "status", cell: (d) => <Status status={d.status} fehler={d.fehler} geloescht={d.geloescht} /> },
  { key: "eingegangen", header: "Eingegangen", cell: (d) => zeit(d.eingegangen_am) },
];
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
    versuch_id: Number(suche.get("versuch_id")) || null,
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

  const pruefstaende = useAbfrage(lesen("/api/pruefstaende"));
  const liste = useAbfrage(lesen("/api/dateien", { suche: { ...filter, seite, je_seite: JE_SEITE } }), {
    alleSekunden: 10,
  });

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
                {/* Auf dem Telefon zeigt das Kit jede Datei als Karte: Name, Status, darunter
                    die übrigen Spalten. Blättern tut die Schnittstelle, 50 je Seite. */}
                <DataTable<Zeile>
                  caption="Messdateien"
                  hideCaption
                  density="compact"
                  rows={daten.zeilen}
                  rowKey={(d) => d.id}
                  columns={SPALTEN}
                  empty="Keine Datei passt zu dieser Auswahl."
                  columnSettings={false}
                  serverPagination={{
                    page: seite - 1,
                    pageSize: JE_SEITE,
                    total: daten.gesamt,
                    onPageChange: (neue) => setze("seite", String(neue + 1)),
                    isLoading: liste.isFetching,
                  }}
                />
              </>
            )}
          </Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
