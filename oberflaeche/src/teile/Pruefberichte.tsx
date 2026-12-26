// Die Fassungen eines Berichts, zu einem Dauerlauf oder zu einem abgelegten Vergleich: ansehen
// (alle), erstellen (Rolle «pruefen»), freigeben (Rolle «fachverantwortung»), und welcher
// Kunde welche bekommen hat.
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
  Input,
} from "@eifi1/ui-kit";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import { ladeHerunter, type Schemas } from "../api/client";
import { type Anfrage, anfrage, lesen } from "../api/wege";
import { zeit } from "../format";
import { ABGELOEST, standWort } from "./berichtsstand";
import { Geladen } from "./Geladen";
import { Knopf } from "./Knopf";
import { Weitergaben } from "./Weitergaben";

type Daten = Schemas["Pruefberichte"];
type Bericht = Schemas["PruefberichtAus"];

/** Wozu die Fassungen gehören. Der Name steht im Dateinamen des PDF. */
interface Reihe {
  art: "versuche" | "vergleiche";
  id: number;
  name: string;
}

const TEXTE: Record<Reihe["art"], { titel: string; beschreibung: string; datei: string }> = {
  versuche: {
    titel: "Prüfbericht",
    beschreibung:
      "Der Dauerlauf als PDF: Ergebnis, Regelgüte, Verlauf, Kollektiv und Herkunft der Daten. Gültig ist er mit der Freigabe durch die Fachverantwortung.",
    datei: "pruefbericht",
  },
  vergleiche: {
    titel: "Vergleichsbericht",
    beschreibung:
      "Der Vergleich als PDF, mit Kennung und Fassung. Gültig ist er mit der Freigabe durch die Fachverantwortung, danach ändert sich eine Fassung nicht mehr.",
    datei: "vergleichsbericht",
  },
};

/** Die Fassungen lesen (get) oder eine neue erstellen (post). */
function fassungenDer(art: "get" | "post", reihe: Reihe): Anfrage<Daten> {
  return reihe.art === "versuche"
    ? anfrage(art, "/api/versuche/{versuch_id}/pruefberichte", { pfad: { versuch_id: reihe.id } })
    : anfrage(art, "/api/vergleiche/{vergleich_id}/pruefberichte", { pfad: { vergleich_id: reihe.id } });
}

/** Warum es gerade nichts zu erstellen gibt. Leer, wenn doch. */
function grundGegenErstellen(d: Daten, ohneRolle: string | undefined): string | undefined {
  if (ohneRolle) return ohneRolle;
  if (d.hindernis) return d.hindernis;
  if (!d.neu_sinnvoll) return "Die jüngste Fassung zeigt schon den heutigen Stand";
  return undefined;
}

function hinweis(d: Daten, art: Reihe["art"]): string {
  if (art === "vergleiche") {
    return d.hindernis
      ? `${d.hindernis}. Erst danach gibt es eine neue Fassung.`
      : "Eine neue Fassung entsteht hier nur von Hand.";
  }
  if (d.fertig && d.neu_sinnvoll) return "Alle geplanten Lastzyklen sind ausgewertet, der Entwurf entsteht von selbst.";
  if (d.fertig) return "Ändern sich die Daten, entsteht von selbst eine neue Fassung.";
  if (d.fehlend) return `Noch ohne Kennwerte: Lastzyklus ${d.fehlend}. Ein Bericht zeigt bis dahin einen Zwischenstand.`;
  return "Von selbst entsteht ein Entwurf, sobald alle geplanten Lastzyklen ausgewertet sind.";
}

function Freigabe({ bericht }: { bericht: Bericht }) {
  const rolle = useRolle("fachverantwortung");
  const [bemerkung, setBemerkung] = useState("");
  const freigabe = useAusloesen(() =>
    anfrage("post", "/api/pruefberichte/{bericht_id}/freigabe", {
      pfad: { bericht_id: bericht.id },
      inhalt: { bemerkung: bemerkung.trim() || null },
    }),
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
      <Knopf
        type="submit"
        variant="accent"
        pending={freigabe.isPending}
        disabled={!rolle.darf}
        disabledReason={rolle.grund}
        fehler={freigabe.error?.message}
      >
        Freigeben
      </Knopf>
    </form>
  );
}

function Pdf({ bericht, reihe }: { bericht: Bericht; reihe: Reihe }) {
  const zusatz = bericht.stand === "freigegeben" ? "" : "-entwurf";
  const laden = useMutation({
    mutationFn: () =>
      ladeHerunter(
        lesen("/api/pruefberichte/{bericht_id}/pdf", { pfad: { bericht_id: bericht.id } }),
        `${TEXTE[reihe.art].datei}-${reihe.name}-${bericht.nummer}${zusatz}.pdf`,
      ),
  });
  return (
    <Knopf
      size="sm"
      variant="secondary"
      pending={laden.isPending}
      fehler={laden.error?.message}
      aria-label={`Fassung ${bericht.nummer} als PDF herunterladen`}
      onClick={() => laden.mutate()}
    >
      Herunterladen
    </Knopf>
  );
}

function spalten(reihe: Reihe, gueltig: number | undefined): DataTableColumn<Bericht>[] {
  return [
    { key: "nummer", header: "Fassung", mobile: "primary", cell: (b) => `Fassung ${b.nummer}` },
    {
      key: "stand",
      header: "Stand",
      role: "status",
      cell: (b) => {
        const { wort, ton } = b.stand === "freigegeben" && b.id !== gueltig ? ABGELOEST : standWort(b.stand);
        return (
          <Chip size="xs" tone={ton}>
            {wort}
          </Chip>
        );
      },
    },
    { key: "erstellt", header: "Erstellt", mobile: "hidden", cell: (b) => `${zeit(b.erstellt_am)}, ${b.erstellt_von}` },
    {
      key: "freigegeben",
      header: "Freigegeben",
      cell: (b) =>
        b.freigegeben_am ? (
          <span title={b.freigegeben_kennung ? `Kennung ${b.freigegeben_kennung}` : undefined}>
            {zeit(b.freigegeben_am)}, {b.freigegeben_von}
            {b.freigegeben_rolle ? ` (${b.freigegeben_rolle})` : ""}
          </span>
        ) : (
          "–"
        ),
    },
    { key: "bemerkung", header: "Bemerkung", cell: (b) => b.bemerkung ?? "–" },
    { key: "pdf", header: "PDF", className: "text-right", headClassName: "text-right", cell: (b) => <Pdf bericht={b} reihe={reihe} /> },
  ];
}

function Liste({ d, reihe }: { d: Daten; reihe: Reihe }) {
  const rolle = useRolle("pruefen");
  const erstellen = useAusloesen(() => fassungenDer("post", reihe));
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
          caption="Fassungen"
          hideCaption
          density="compact"
          rows={d.berichte}
          rowKey={(b) => b.id}
          columns={spalten(reihe, d.berichte.find((b) => b.stand === "freigegeben")?.id)}
          paginated={false}
          columnSettings={false}
        />
      ) : null}
      {offen ? <Freigabe key={offen.id} bericht={offen} /> : null}
      <div className="flex flex-wrap items-center gap-3">
        <Knopf
          variant="secondary"
          size="sm"
          pending={erstellen.isPending}
          disabled={gesperrt !== undefined}
          disabledReason={gesperrt}
          fehler={erstellen.error?.message}
          onClick={() => erstellen.mutate()}
        >
          {d.berichte.length > 0 ? "Neue Fassung erstellen" : `${TEXTE[reihe.art].titel} erstellen`}
        </Knopf>
        <span className="text-sm text-muted">{hinweis(d, reihe.art)}</span>
      </div>
      <Weitergaben d={d} />
    </div>
  );
}

export function PruefberichteKarte({ reihe }: { reihe: Reihe }) {
  const daten = useAbfrage(fassungenDer("get", reihe), { alleSekunden: 30 });
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">{TEXTE[reihe.art].titel}</CardTitle>
        <CardDescription>{TEXTE[reihe.art].beschreibung}</CardDescription>
      </CardHeader>
      <CardContent>
        <Geladen abfrage={daten}>{(d) => <Liste d={d} reihe={reihe} />}</Geladen>
      </CardContent>
    </Card>
  );
}
