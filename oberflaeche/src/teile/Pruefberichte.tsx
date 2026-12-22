// Die Prüfberichte zu einem Dauerlauf: ansehen (alle), erstellen (Rolle «pruefen»),
// freigeben (Rolle «fachverantwortung»).
import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  DataTable,
  type DataTableColumn,
  Input,
} from "@eifi1/ui-kit";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import { ladeHerunter, type Schemas } from "../api/client";
import { zeit } from "../format";
import { Geladen } from "./Geladen";

type Daten = Schemas["Pruefberichte"];
type Bericht = Schemas["PruefberichtAus"];

const STAND: Record<Bericht["stand"], { wort: string; ton: "success" | "warning" | "neutral" }> = {
  entwurf: { wort: "Entwurf", ton: "warning" },
  freigegeben: { wort: "freigegeben", ton: "success" },
  ueberholt: { wort: "überholt", ton: "neutral" },
};

/** Warum es gerade nichts zu erstellen gibt. Leer, wenn doch. */
function grundGegenErstellen(d: Daten, ohneRolle: string | undefined): string | undefined {
  if (ohneRolle) return ohneRolle;
  if (!d.moeglich) return "Es gibt noch keine freigegebenen Kennwerte";
  if (!d.neu_sinnvoll) return "Die jüngste Fassung zeigt schon den heutigen Stand";
  return undefined;
}

function hinweis(d: Daten): string {
  if (d.fertig && d.neu_sinnvoll) return "Alle geplanten Lastzyklen sind ausgewertet, der Entwurf entsteht von selbst.";
  if (d.fertig) return "Ändern sich die Daten, entsteht von selbst eine neue Fassung.";
  if (d.fehlend) return `Noch ohne Kennwerte: Lastzyklus ${d.fehlend}. Ein Bericht zeigt bis dahin einen Zwischenstand.`;
  return "Von selbst entsteht ein Entwurf, sobald alle geplanten Lastzyklen ausgewertet sind.";
}

function Freigabe({ bericht }: { bericht: Bericht }) {
  const rolle = useRolle("fachverantwortung");
  const [bemerkung, setBemerkung] = useState("");
  const freigabe = useAusloesen<Daten>(
    () => `/api/pruefberichte/${bericht.id}/freigabe`,
    () => ({ bemerkung: bemerkung.trim() || null }),
  );
  return (
    <form
      className="flex flex-col gap-3 sm:flex-row sm:items-end"
      aria-label={`Fassung ${bericht.nummer} freigeben`}
      onSubmit={(e) => {
        e.preventDefault();
        freigabe.mutate();
      }}
    >
      <div className="grow">
        <Input
          label={`Bemerkung zur Freigabe von Fassung ${bericht.nummer}`}
          value={bemerkung}
          maxLength={500}
          disabled={!rolle.darf}
          onChange={(e) => setBemerkung(e.target.value)}
          placeholder="Steht danach im Prüfbericht"
        />
      </div>
      <Button
        type="submit"
        variant="accent"
        pending={freigabe.isPending}
        disabled={!rolle.darf}
        disabledReason={rolle.grund}
        refused={freigabe.error?.message}
      >
        Freigeben
      </Button>
    </form>
  );
}

function Pdf({ bericht, versuch }: { bericht: Bericht; versuch: string }) {
  const zusatz = bericht.stand === "freigegeben" ? "" : "-entwurf";
  const laden = useMutation({
    mutationFn: () =>
      ladeHerunter(`/api/pruefberichte/${bericht.id}/pdf`, `pruefbericht-${versuch}-${bericht.nummer}${zusatz}.pdf`),
  });
  return (
    <Button
      size="sm"
      variant="secondary"
      pending={laden.isPending}
      refused={laden.error?.message}
      aria-label={`Fassung ${bericht.nummer} als PDF herunterladen`}
      onClick={() => laden.mutate()}
    >
      Herunterladen
    </Button>
  );
}

function spalten(versuch: string): DataTableColumn<Bericht>[] {
  return [
    { key: "nummer", header: "Fassung", mobile: "primary", cell: (b) => `Fassung ${b.nummer}` },
    {
      key: "stand",
      header: "Stand",
      role: "status",
      cell: (b) => (
        <Chip size="xs" tone={STAND[b.stand].ton}>
          {STAND[b.stand].wort}
        </Chip>
      ),
    },
    { key: "erstellt", header: "Erstellt", mobile: "hidden", cell: (b) => `${zeit(b.erstellt_am)}, ${b.erstellt_von}` },
    {
      key: "freigegeben",
      header: "Freigegeben",
      cell: (b) => (b.freigegeben_am ? `${zeit(b.freigegeben_am)}, ${b.freigegeben_von}` : "–"),
    },
    { key: "bemerkung", header: "Bemerkung", cell: (b) => b.bemerkung ?? "–" },
    { key: "pdf", header: "PDF", className: "text-right", headClassName: "text-right", cell: (b) => <Pdf bericht={b} versuch={versuch} /> },
  ];
}

function Liste({ d, versuchId, versuch }: { d: Daten; versuchId: number; versuch: string }) {
  const rolle = useRolle("pruefen");
  const erstellen = useAusloesen<Daten>(() => `/api/versuche/${versuchId}/pruefberichte`);
  const gesperrt = grundGegenErstellen(d, rolle.grund);
  const offen = d.berichte.find((b) => b.stand === "entwurf");
  const veraltet = d.berichte.length > 0 && !d.berichte[0].aktuell;
  return (
    <div className="flex flex-col gap-4">
      {veraltet ? (
        <AlertBanner tone="info">
          Seit Fassung {d.berichte[0].nummer} haben sich die Daten geändert, etwa durch eine Nachlieferung,
          eine neue Rechnung oder berichtigte Stammdaten.
        </AlertBanner>
      ) : null}
      {d.berichte.length > 0 ? (
        <DataTable<Bericht>
          caption="Prüfberichte"
          hideCaption
          density="compact"
          rows={d.berichte}
          rowKey={(b) => b.id}
          columns={spalten(versuch)}
          paginated={false}
          columnSettings={false}
        />
      ) : null}
      {offen ? <Freigabe key={offen.id} bericht={offen} /> : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          size="sm"
          pending={erstellen.isPending}
          disabled={gesperrt !== undefined}
          disabledReason={gesperrt}
          refused={erstellen.error?.message}
          onClick={() => erstellen.mutate()}
        >
          {d.berichte.length > 0 ? "Neue Fassung erstellen" : "Prüfbericht erstellen"}
        </Button>
        <span className="text-sm text-muted">{hinweis(d)}</span>
      </div>
    </div>
  );
}

export function PruefberichteKarte({ versuchId, versuch }: { versuchId: number; versuch: string }) {
  const daten = useAbfrage<Daten>(`/api/versuche/${versuchId}/pruefberichte`, undefined, { alleSekunden: 30 });
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Prüfbericht</CardTitle>
        <CardDescription>
          Der Dauerlauf als PDF: Ergebnis, Regelgüte, Verlauf, Kollektiv und Herkunft der Daten. Gültig ist er mit
          der Freigabe durch die Fachverantwortung.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Geladen abfrage={daten}>{(d) => <Liste d={d} versuchId={versuchId} versuch={versuch} />}</Geladen>
      </CardContent>
    </Card>
  );
}
