import { BulkActionBar, Card, CardContent, DataTable, type DataTableColumn } from "@eifi1/ui-kit";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import { ladeHerunter, type Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { ganz, tag } from "../format";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type Versuch = Schemas["VersuchZeile"];

// Dieselbe Grenze prüft die Schnittstelle
const HOECHSTENS = 6;
const ZAHL = { className: "text-right tabular-nums", headClassName: "text-right" };

// Auf dem Telefon bleiben je Karte Prüfling, Lastzyklen und Zeitraum, der Rest steht am Versuch
const SPALTEN: DataTableColumn<Versuch>[] = [
  { key: "name", header: "Versuch", mobile: "primary", cell: (v) => <Verweis zu={`/versuche/${v.id}`}>{v.name}</Verweis> },
  { key: "pruefstand", header: "Prüfstand", mobile: "hidden", cell: (v) => v.pruefstand },
  { key: "messprogramm", header: "Messprogramm", mobile: "hidden", cell: (v) => v.messprogramm ?? "–" },
  { key: "auftrag", header: "Auftrag", mobile: "hidden", cell: (v) => v.auftrag ?? "–" },
  { key: "projekt", header: "Projekt", mobile: "hidden", cell: (v) => v.projekt ?? "–" },
  { key: "pruefling", header: "Prüfling", cell: (v) => v.pruefling ?? "–" },
  { key: "dateien", header: "Lastzyklen", ...ZAHL, cell: (v) => ganz(v.dateien) },
  { key: "geprueft", header: "geprüft", mobile: "hidden", ...ZAHL, cell: (v) => ganz(v.geprueft) },
  {
    key: "zeitraum",
    header: "Zeitraum",
    cell: (v) => (
      <>
        {tag(v.erster_start)} bis {tag(v.letzter_start)}
      </>
    ),
  },
];

function grundGegenVergleich(anzahl: number): string | undefined {
  if (anzahl < 2) return "Für einen Vergleich braucht es mindestens zwei Läufe";
  if (anzahl > HOECHSTENS) return `Vergleichen lassen sich höchstens ${HOECHSTENS} Läufe`;
  return undefined;
}

/** gewaehlt in der Reihenfolge des Ankreuzens: Der erste Lauf ist der Bezug. */
function Vergleich({ gewaehlt, beiAufheben }: { gewaehlt: Versuch[]; beiAufheben: () => void }) {
  const ids = gewaehlt.map((v) => v.id);
  const vergleich = useMutation({
    mutationFn: (laeufe: number[]) =>
      ladeHerunter(
        lesen("/api/vergleich/pdf", { suche: { versuch_id: laeufe } }),
        `vergleich-${gewaehlt.map((v) => v.name).join("-")}.pdf`,
      ),
  });
  const zumVergleich = useNavigate();
  const rolle = useRolle("pruefen");
  const ablegen = useAusloesen((versuch_ids: number[]) =>
    anfrage("post", "/api/vergleiche", { inhalt: { versuch_ids } }),
  );
  // Ein Fehler gilt für die Auswahl, mit der er entstand
  const fehler = (m: { error: Error | null; variables?: number[] }) =>
    m.variables?.join() === ids.join() ? m.error?.message : undefined;
  const grund = grundGegenVergleich(gewaehlt.length);
  return (
    <BulkActionBar
      count={gewaehlt.length}
      onClear={beiAufheben}
      variant={{ base: "floating", md: "sticky" }}
      panel={
        gewaehlt.length > 0 ? (
          <p className="text-sm">Bezug ist {gewaehlt[0].name}, der zuerst gewählte Lauf. Gegen ihn stehen die Abweichungen.</p>
        ) : null
      }
    >
      <Knopf
        size="sm"
        variant="accent"
        pending={vergleich.isPending}
        disabled={grund !== undefined}
        disabledReason={grund}
        fehler={fehler(vergleich)}
        onClick={() => vergleich.mutate(ids)}
      >
        Vergleich als PDF
      </Knopf>
      <Knopf
        size="sm"
        variant="secondary"
        pending={ablegen.isPending}
        disabled={grund !== undefined || !rolle.darf}
        disabledReason={rolle.grund ?? grund}
        fehler={fehler(ablegen)}
        onClick={() => ablegen.mutate(ids, { onSuccess: (v) => void zumVergleich(`/vergleiche/${v.id}`) })}
      >
        Als Bericht ablegen
      </Knopf>
    </BulkActionBar>
  );
}

function Liste({ versuche }: { versuche: Versuch[] }) {
  const [auswahl, setAuswahl] = useState<number[]>([]);
  const waehlbar = versuche.filter((v) => v.vergleichbar);
  const gewaehlt = auswahl.flatMap((id) => waehlbar.find((v) => v.id === id) ?? []);
  const setze = (zeilen: Versuch[], an: boolean) =>
    setAuswahl((vorher) => {
      const ids = zeilen.map((v) => v.id);
      return an ? [...new Set([...vorher, ...ids])] : vorher.filter((id) => !ids.includes(id));
    });
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Zum Vergleichen zwei bis sechs Läufe ankreuzen, auf dem Telefon einen lange drücken. Wählbar ist ein Lauf mit
        freigegebenen Kennwerten. Als Bericht ablegen lässt sich ein Vergleich, wenn zu jedem Lauf der aktuelle
        Prüfbericht freigegeben ist.
      </p>
      <Vergleich gewaehlt={gewaehlt} beiAufheben={() => setAuswahl([])} />
      <DataTable<Versuch>
        caption="Versuche"
        hideCaption
        density="compact"
        rows={versuche}
        rowKey={(v) => v.id}
        rowName={(v) => v.name}
        columns={SPALTEN}
        empty="Noch kein Versuch."
        paginated={false}
        columnSettings={false}
        selection={{
          isSelectable: (v) => v.vergleichbar,
          isSelected: (v) => auswahl.includes(v.id),
          onToggle: (v, an) => setze([v], an),
          onToggleMany: setze,
          allSelected: waehlbar.length > 0 && gewaehlt.length === waehlbar.length,
          someSelected: gewaehlt.length > 0,
          onToggleAll: (an) => setze(waehlbar, an),
        }}
      />
    </div>
  );
}

export function Versuche() {
  const versuche = useAbfrage(lesen("/api/versuche"), { alleSekunden: 30 });
  return (
    <Seite titel="Versuche" beschreibung="Jeder Dauerlauf mit seinen Lastzyklen. Ein Lastzyklus ist eine Messdatei.">
      <Card>
        <CardContent className="pt-6">
          <Geladen abfrage={versuche}>{(daten) => <Liste versuche={daten} />}</Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
