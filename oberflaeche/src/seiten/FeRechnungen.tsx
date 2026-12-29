// FE-Rechnungen: eine neue starten und sehen, wie weit die anderen sind.
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Checkbox,
  Chip,
  DataTable,
  type DataTableColumn,
  Input,
  NumberField,
  Select,
} from "@eifi1/ui-kit";
import { useState } from "react";
import { useNavigate } from "react-router";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { ganz, zahl, zeit } from "../format";
import { anteil, FE_STATUS, type Rechnung } from "../teile/fe";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

const NETZE: Record<Rechnung["netz"], string> = {
  grob: "grob (48 Elemente, etwa eine Sekunde)",
  mittel: "mittel (384 Elemente, einige Sekunden)",
  fein: "fein (1296 Elemente, etwa 20 Sekunden)",
};

const SPALTEN: DataTableColumn<Rechnung>[] = [
  { key: "name", header: "Rechnung", mobile: "primary", cell: (r) => <Verweis zu={`/fe-rechnungen/${r.id}`}>{r.name}</Verweis> },
  {
    key: "status",
    header: "Stand",
    role: "status",
    cell: (r) => (
      <Chip size="xs" tone={FE_STATUS[r.status].ton}>
        {FE_STATUS[r.status].wort}
      </Chip>
    ),
  },
  { key: "fortschritt", header: "Fortschritt", cell: (r) => `${Math.round(100 * anteil(r))} %` },
  { key: "iterationen", header: "Iterationen", cell: (r) => ganz(r.iterationen) },
  {
    key: "weg",
    header: "Weg",
    mobile: "hidden",
    cell: (r) => `${zahl(r.weg_mm)} mm${r.rueckweg_mm === null ? "" : `, dann ${zahl(r.rueckweg_mm)} mm`}`,
  },
  { key: "netz", header: "Netz", mobile: "hidden", cell: (r) => r.netz },
  { key: "angelegt", header: "Gestartet", mobile: "hidden", cell: (r) => `${zeit(r.angelegt_am)}, ${r.angelegt_von}` },
];

function Starten() {
  const rolle = useRolle("pruefen");
  const navigiere = useNavigate();
  const [name, setName] = useState("");
  const [weg, setWeg] = useState(0.6);
  const [zurueck, setZurueck] = useState(true);
  const [rueckweg, setRueckweg] = useState(-0.3);
  const [netz, setNetz] = useState<Rechnung["netz"]>("mittel");
  const [weite, setWeite] = useState(0.00001);
  const starten = useAusloesen((inhalt: Schemas["FeEin"]) => anfrage("post", "/api/fe-rechnungen", { inhalt }));
  const fehlt = weg === 0 ? "Der Weg darf nicht 0 sein" : name.trim() === "" ? "Es fehlt noch ein Name" : undefined;
  const grund = rolle.grund ?? fehlt;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Neue Rechnung</CardTitle>
        <CardDescription>
          Ein erfundener Zugstab aus Stahl, 60 mm lang, unten eingespannt und oben gezogen oder gestaucht. CalculiX
          rechnet ihn nichtlinear, es läuft immer nur eine Rechnung.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          aria-label="Neue Rechnung"
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            starten.mutate(
              { name, weg_mm: weg, rueckweg_mm: zurueck ? rueckweg : null, netz, kleinste_weite: weite },
              { onSuccess: (v) => void navigiere(`/fe-rechnungen/${v.rechnung.id}`) },
            );
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Input label="Name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
            <Select label="Netz" value={netz} onChange={(e) => setNetz(e.target.value as Rechnung["netz"])}>
              {Object.entries(NETZE).map(([wert, text]) => (
                <option key={wert} value={wert}>
                  {text}
                </option>
              ))}
            </Select>
            <NumberField
              label="Kleinste Schrittweite"
              hint="Darunter gibt der Solver auf. Mit 0,5 scheitert, was sich nur in kleinen Inkrementen lösen lässt"
              value={weite}
              min={0.000001}
              max={0.5}
              digits={6}
              onCommit={setWeite}
            />
            <NumberField label="Weg im Schritt 1" hint="Negativ staucht" value={weg} min={-40} max={20} digits={2} unit="mm" onCommit={setWeg} />
            <Checkbox label="Schritt 2: zurückfahren" checked={zurueck} onChange={(e) => setZurueck(e.target.checked)} />
            {zurueck ? (
              <NumberField label="Weg im Schritt 2" value={rueckweg} min={-40} max={20} digits={2} unit="mm" onCommit={setRueckweg} />
            ) : null}
          </div>
          <Knopf
            type="submit"
            pending={starten.isPending}
            disabled={grund !== undefined}
            disabledReason={grund}
            fehler={starten.error?.message}
          >
            Rechnen
          </Knopf>
        </form>
      </CardContent>
    </Card>
  );
}

export function FeRechnungen() {
  const rechnungen = useAbfrage(lesen("/api/fe-rechnungen"), { alleSekunden: 10 });
  return (
    <Seite
      titel="FE-Rechnungen"
      beschreibung="Rechnungen mit CalculiX. Der Fortschritt erscheint, sobald der Solver ihn meldet."
    >
      <Starten />
      <Card>
        <CardContent className="pt-6">
          <Geladen abfrage={rechnungen}>
            {(daten) => (
              <DataTable<Rechnung>
                caption="FE-Rechnungen"
                columns={SPALTEN}
                rows={daten}
                rowKey={(r) => r.id}
                empty="Noch keine Rechnung"
              />
            )}
          </Geladen>
        </CardContent>
      </Card>
    </Seite>
  );
}
