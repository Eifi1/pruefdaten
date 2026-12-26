// Pflege eines Versuchs: Stammdaten berichtigen (Rolle «pruefen»), Grenzen der Regelgüte
// setzen (Rolle «fachverantwortung»), und was wann von wem geändert wurde.
import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  DescriptionItem,
  DescriptionList,
  Input,
  NumberField,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { ganz, zahl, zeit } from "../format";

type Versuch = Schemas["VersuchZeile"];
type Stammdaten = Schemas["Stammdaten"];

/** Leeres Textfeld heisst: keine Angabe. */
function oderNull(text: string): string | null {
  return text.trim() === "" ? null : text.trim();
}

export function StammdatenKarte({ v }: { v: Versuch }) {
  const rolle = useRolle("pruefen");
  const [bearbeiten, setBearbeiten] = useState(false);
  const [auftrag, setAuftrag] = useState(v.auftrag ?? "");
  const [projekt, setProjekt] = useState(v.projekt ?? "");
  const [pruefling, setPruefling] = useState(v.pruefling ?? "");
  const [geplant, setGeplant] = useState<number | null>(v.lastzyklen_geplant);
  const speichern = useAusloesen((inhalt: Stammdaten) =>
    anfrage("patch", "/api/versuche/{versuch_id}", { pfad: { versuch_id: v.id }, inhalt }),
  );

  const beginne = () => {
    setAuftrag(v.auftrag ?? "");
    setProjekt(v.projekt ?? "");
    setPruefling(v.pruefling ?? "");
    setGeplant(v.lastzyklen_geplant);
    speichern.reset();
    setBearbeiten(true);
  };
  const geaendert: Stammdaten = {};
  if (oderNull(auftrag) !== v.auftrag) geaendert.auftrag = oderNull(auftrag);
  if (oderNull(projekt) !== v.projekt) geaendert.projekt = oderNull(projekt);
  if (oderNull(pruefling) !== v.pruefling) geaendert.pruefling = oderNull(pruefling);
  if (geplant !== v.lastzyklen_geplant) geaendert.lastzyklen_geplant = geplant;

  return (
    <Card>
      <CardContent className="flex flex-col gap-4 pt-6">
        {bearbeiten ? (
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              speichern.mutate(geaendert, { onSuccess: () => setBearbeiten(false) });
            }}
          >
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Input label="Auftrag" value={auftrag} maxLength={50} onChange={(e) => setAuftrag(e.target.value)} />
              <Input label="Projekt" value={projekt} maxLength={50} onChange={(e) => setProjekt(e.target.value)} />
              <Input label="Prüfling" value={pruefling} maxLength={50} onChange={(e) => setPruefling(e.target.value)} />
              <NumberField
                label="Lastzyklen geplant"
                value={geplant}
                nullable
                min={1}
                digits={0}
                onCommit={(wert) => setGeplant(wert)}
              />
            </div>
            {speichern.error ? <AlertBanner tone="danger">{speichern.error.message}</AlertBanner> : null}
            <div className="flex gap-2">
              <Button type="submit" pending={speichern.isPending} disabled={Object.keys(geaendert).length === 0}>
                Speichern
              </Button>
              <Button type="button" variant="secondary" onClick={() => setBearbeiten(false)}>
                Abbrechen
              </Button>
            </div>
          </form>
        ) : (
          <DescriptionList layout="cards" columns={6}>
            <DescriptionItem term="Prüfstand">{v.pruefstand}</DescriptionItem>
            <DescriptionItem term="Messprogramm">{v.messprogramm ?? "–"}</DescriptionItem>
            <DescriptionItem term="Auftrag">{v.auftrag ?? "–"}</DescriptionItem>
            <DescriptionItem term="Projekt">{v.projekt ?? "–"}</DescriptionItem>
            <DescriptionItem term="Prüfling">{v.pruefling ?? "–"}</DescriptionItem>
            <DescriptionItem term="Lastzyklen">
              {ganz(v.geprueft)} geprüft von {ganz(v.dateien)}
              {v.lastzyklen_geplant ? `, ${ganz(v.lastzyklen_geplant)} geplant` : ""}
            </DescriptionItem>
          </DescriptionList>
        )}
        {bearbeiten ? null : (
          <div>
            <Button variant="secondary" size="sm" disabled={!rolle.darf} disabledReason={rolle.grund} onClick={beginne}>
              Stammdaten berichtigen
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Die Grenzen der Regelgüte dieses Versuchs, für die Fachverantwortung zu ändern. */
export function GrenzenPflege({ versuchId, grenzen }: { versuchId: number; grenzen: Schemas["Grenze"][] }) {
  const rolle = useRolle("fachverantwortung");
  return (
    <div className="flex flex-col gap-3">
      {grenzen.map((g) => (
        // Neue Werte von der Schnittstelle stellen das Formular neu auf
        <EineGrenze
          key={`${g.regelkreis}/${g.r2_mindestens}/${g.abweichung_hoechstens}`}
          versuchId={versuchId}
          grenze={g}
          darf={rolle.darf}
          grund={rolle.grund}
        />
      ))}
    </div>
  );
}

function EineGrenze({
  versuchId,
  grenze,
  darf,
  grund,
}: {
  versuchId: number;
  grenze: Schemas["Grenze"];
  darf: boolean;
  grund: string | undefined;
}) {
  const [r2, setR2] = useState(grenze.r2_mindestens);
  const [prozent, setProzent] = useState(100 * grenze.abweichung_hoechstens);
  const pfad = { versuch_id: versuchId, regelkreis: grenze.regelkreis };
  /** Ohne Werte gilt wieder die übliche Grenze. */
  const setzen = useAusloesen((inhalt: Schemas["GrenzeEin"] | null) =>
    inhalt
      ? anfrage("put", "/api/versuche/{versuch_id}/grenzen/{regelkreis}", { pfad, inhalt })
      : anfrage("delete", "/api/versuche/{versuch_id}/grenzen/{regelkreis}", { pfad }),
  );
  const anders = r2 !== grenze.r2_mindestens || Math.abs(prozent - 100 * grenze.abweichung_hoechstens) > 1e-9;
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      aria-label={`Grenzen für ${grenze.regelkreis}`}
      onSubmit={(e) => {
        e.preventDefault();
        setzen.mutate({ r2_mindestens: r2, abweichung_hoechstens: prozent / 100 });
      }}
    >
      <span className="pb-2 font-medium">
        {grenze.regelkreis} {grenze.eigen ? "(für diesen Versuch)" : "(üblich)"}
      </span>
      <div className="w-44">
        <NumberField label="R² mindestens" value={r2} min={0} max={1} digits={4} onCommit={setR2} disabled={!darf} />
      </div>
      <div className="w-44">
        <NumberField
          label="Abweichung höchstens"
          value={prozent}
          min={0.1}
          max={100}
          digits={1}
          unit="%"
          onCommit={setProzent}
          disabled={!darf}
        />
      </div>
      <Button type="submit" size="sm" pending={setzen.isPending} disabled={!darf || !anders} disabledReason={grund}>
        Setzen
      </Button>
      {grenze.eigen ? (
        <Button type="button" size="sm" variant="secondary" disabled={!darf} disabledReason={grund} onClick={() => setzen.mutate(null)}>
          Übliche Grenze
        </Button>
      ) : null}
      {setzen.error ? <AlertBanner tone="danger">{setzen.error.message}</AlertBanner> : null}
    </form>
  );
}

const FELD: Record<string, string> = {
  auftrag: "Auftrag",
  projekt: "Projekt",
  pruefling: "Prüfling",
  lastzyklen_geplant: "Lastzyklen geplant",
};

export function Aenderungen({ versuchId }: { versuchId: number }) {
  const liste = useAbfrage(lesen("/api/versuche/{versuch_id}/aenderungen", { pfad: { versuch_id: versuchId } }));
  if (!liste.data?.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Berichtigungen</CardTitle>
        <CardDescription>Was in der Oberfläche an diesem Versuch geändert wurde, das Jüngste zuerst.</CardDescription>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Berichtigungen am Versuch">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Zeit</TableHeaderCell>
              <TableHeaderCell>Wer</TableHeaderCell>
              <TableHeaderCell>Was</TableHeaderCell>
              <TableHeaderCell>Vorher</TableHeaderCell>
              <TableHeaderCell>Nachher</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {liste.data.map((a, i) => (
              <TableRow key={i}>
                <TableCell>{zeit(a.zeit)}</TableCell>
                <TableCell>{a.wer}</TableCell>
                <TableCell>{FELD[a.feld] ?? a.feld}</TableCell>
                <TableCell>{wert(a.alt)}</TableCell>
                <TableCell>{wert(a.neu)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function wert(text: string | null): string {
  if (text === null) return "–";
  const zahlWert = Number(text);
  return text.trim() !== "" && !Number.isNaN(zahlWert) && text.includes(".") ? zahl(zahlWert) : text;
}
