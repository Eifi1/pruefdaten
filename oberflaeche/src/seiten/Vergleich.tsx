import { Card, CardContent, CardDescription, CardHeader, CardTitle, Chip, DataTable, type DataTableColumn } from "@eifi1/ui-kit";
import { useParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { PruefberichteKarte } from "../teile/Pruefberichte";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Daten = Schemas["VergleichAus"];
type Lauf = Daten["laeufe"][number];

function spalten(bezug: number): DataTableColumn<Lauf>[] {
  return [
    { key: "name", header: "Lauf", mobile: "primary", cell: (l) => <Verweis zu={`/versuche/${l.versuch_id}`}>{l.name}</Verweis> },
    { key: "rolle", header: "Im Vergleich", cell: (l) => (l.versuch_id === bezug ? "Bezug" : "verglichen") },
    { key: "pruefstand", header: "Prüfstand", cell: (l) => l.pruefstand },
    {
      key: "pruefbericht",
      header: "Prüfbericht",
      role: "status",
      cell: (l) => (
        <Chip size="xs" tone={l.freigegeben ? "success" : "warning"}>
          {l.pruefbericht}
        </Chip>
      ),
    },
  ];
}

export function Vergleich() {
  const { vergleichId } = useParams();
  const vergleich = useAbfrage(lesen("/api/vergleiche/{vergleich_id}", { pfad: { vergleich_id: Number(vergleichId) } }), { alleSekunden: 30 });
  const v = vergleich.data;
  return (
    <Seite
      titel={v?.kennung ?? "Vergleich"}
      beschreibung={v ? `${v.laeufe.length} Dauerläufe, angelegt am ${zeit(v.angelegt_am)} von ${v.angelegt_von}` : undefined}
    >
      <Geladen abfrage={vergleich}>
        {(d) => (
          <>
            <PruefberichteKarte reihe={{ art: "vergleiche", id: d.id, name: d.kennung }} />
            <Card>
              <CardHeader>
                <CardTitle as="h2">Verglichene Läufe</CardTitle>
                <CardDescription>
                  Eine Fassung lässt sich erstellen und freigeben, wenn zu jedem Lauf der aktuelle Prüfbericht freigegeben
                  ist.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <DataTable<Lauf>
                  caption="Verglichene Läufe"
                  hideCaption
                  density="compact"
                  rows={d.laeufe}
                  rowKey={(l) => l.versuch_id}
                  columns={spalten(d.laeufe[0].versuch_id)}
                  paginated={false}
                  columnSettings={false}
                />
              </CardContent>
            </Card>
          </>
        )}
      </Geladen>
    </Seite>
  );
}
