import {
  AlertBanner,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  DataTable,
  type DataTableColumn,
  DescriptionItem,
  DescriptionList,
} from "@eifi1/ui-kit";

import { useAbfrage, useIch } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Ich = Schemas["Ich"];
type Gruppe = Schemas["Gruppe"];
type Handlung = Schemas["Handlung"];

const DARF: Record<string, string> = {
  lesen: "alles ansehen und herunterladen",
  pruefen: "Quarantäne klären, Berichte erstellen, Weitergaben eintragen",
  fachverantwortung: "Rechenvorschriften, Regeln und Berichte freigeben, Grenzen setzen",
  verwaltung: "den Abgleich auslösen, fehlende Dateien zurückholen",
};

const GRUPPEN: DataTableColumn<Gruppe>[] = [
  { key: "name", header: "Gruppe beim Anmeldedienst", mobile: "primary", cell: (g) => g.name },
  {
    key: "rolle",
    header: "Rolle hier",
    cell: (g) => (g.rolle ? <Chip size="xs">{g.rolle}</Chip> : <span className="text-muted">keine</span>),
  },
];

const HANDLUNGEN: DataTableColumn<Handlung>[] = [
  { key: "zeit", header: "Zeit", cell: (h) => zeit(h.zeit) },
  { key: "was", header: "Was", mobile: "primary", cell: (h) => <Verweis zu={h.verweis}>{h.was}</Verweis> },
  { key: "name", header: "Als", cell: (h) => h.name },
  { key: "rolle", header: "Mit der Rolle", cell: (h) => h.rolle ?? "–" },
];

function Person({ ich }: { ich: Ich }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">{ich.name}</CardTitle>
        <CardDescription>
          Neben dem Namen steht bei jeder Handlung die Kennung: Sie ist eindeutig und ändert sich nie.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <DescriptionList layout="cards" columns={3}>
          <DescriptionItem term="Kennung">
            <span className="break-all">{ich.kennung}</span>
          </DescriptionItem>
          <DescriptionItem term="Angemeldet über">
            <span className="break-all">{ich.aussteller ?? "lokale Entwicklung, ohne Anmeldung"}</span>
          </DescriptionItem>
          <DescriptionItem term="Zugang gilt bis">
            {ich.gilt_bis ? `${zeit(ich.gilt_bis)}, wird von selbst erneuert` : "ohne Ende"}
          </DescriptionItem>
        </DescriptionList>
        <ul className="flex flex-col gap-2 text-sm" aria-label="Rollen">
          {ich.rollen.map((r) => (
            <li key={r} className="flex flex-wrap items-center gap-2">
              <Chip size="xs" tone="success">
                {r}
              </Chip>
              {DARF[r]}
            </li>
          ))}
        </ul>
        {ich.aussteller ? (
          <DataTable<Gruppe>
            caption="Gruppen"
            hideCaption
            density="compact"
            rows={ich.gruppen}
            rowKey={(g) => g.name}
            columns={GRUPPEN}
            empty="Der Anmeldedienst nennt keine Gruppe."
            paginated={false}
            columnSettings={false}
          />
        ) : null}
      </CardContent>
    </Card>
  );
}

/** Wer angemeldet ist, warum die Person darf, was sie darf, und was unter ihr festgehalten ist. */
export function Zugang() {
  const ich = useIch();
  const handlungen = useAbfrage(lesen("/api/ich/handlungen"), { alleSekunden: 30 });
  return (
    <Seite titel="Mein Zugang" beschreibung="Person, Gruppen und Rollen, wie die Schnittstelle sie sieht.">
      {ich.data && !ich.data.rollen.includes("lesen") ? (
        <AlertBanner tone="warning">
          Dieses Konto hat hier keinen Zugang: Keine seiner Gruppen gibt die Rolle «lesen». Die Gruppen vergibt, wer
          die Konten verwaltet.
        </AlertBanner>
      ) : null}
      <Geladen abfrage={ich}>{(d) => <Person ich={d} />}</Geladen>
      <Card>
        <CardHeader>
          <CardTitle as="h2">Eigene Handlungen</CardTitle>
          <CardDescription>
            Die letzten 50 unter dieser Kennung. Einträge von früher, als nur der Name gespeichert wurde, fehlen hier.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Geladen abfrage={handlungen}>
            {(d) => (
              <DataTable<Handlung>
                caption="Eigene Handlungen"
                hideCaption
                density="compact"
                rows={d}
                rowKey={(h) => `${h.zeit} ${h.was}`}
                columns={HANDLUNGEN}
                empty="Noch nichts festgehalten."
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
