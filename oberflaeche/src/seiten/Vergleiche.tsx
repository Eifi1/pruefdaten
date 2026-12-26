import { Card, CardContent, Chip, DataTable, type DataTableColumn } from "@eifi1/ui-kit";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { standWort } from "../teile/berichtsstand";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Vergleich = Schemas["VergleichAus"];

const SPALTEN: DataTableColumn<Vergleich>[] = [
  { key: "kennung", header: "Vergleich", mobile: "primary", cell: (v) => <Verweis zu={`/vergleiche/${v.id}`}>{v.kennung}</Verweis> },
  {
    key: "stand",
    header: "Stand",
    role: "status",
    cell: (v) => {
      const { wort, ton } = standWort(v.stand, v.aktuell);
      return (
        <Chip size="xs" tone={ton}>
          {wort}
        </Chip>
      );
    },
  },
  { key: "fassung", header: "Fassung", cell: (v) => `Fassung ${v.fassung}` },
  { key: "bezug", header: "Bezug", cell: (v) => v.laeufe[0].name },
  { key: "laeufe", header: "Verglichen mit", cell: (v) => v.laeufe.slice(1).map((l) => l.name).join(", ") },
  { key: "angelegt", header: "Angelegt", mobile: "hidden", cell: (v) => `${zeit(v.angelegt_am)}, ${v.angelegt_von}` },
];

export function Vergleiche() {
  const vergleiche = useAbfrage(lesen("/api/vergleiche"), { alleSekunden: 30 });
  return (
    <Seite
      titel="Vergleiche"
      beschreibung="Als Bericht abgelegte Vergleiche mehrerer Dauerläufe, mit Fassungen und Freigabe."
    >
      <Card>
        <CardContent className="flex flex-col gap-4 pt-6">
          <p className="text-sm text-muted">
            Einen neuen anlegen: auf der Seite <Verweis zu="/versuche">Versuche</Verweis> die Läufe ankreuzen und «Als
            Bericht ablegen».
          </p>
          <Geladen abfrage={vergleiche}>
            {(daten) => (
              <DataTable<Vergleich>
                caption="Vergleiche"
                hideCaption
                density="compact"
                rows={daten}
                rowKey={(v) => v.id}
                columns={SPALTEN}
                empty="Noch kein Vergleich abgelegt."
                paginated={false}
                columnSettings={false}
              />
            )}
          </Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
