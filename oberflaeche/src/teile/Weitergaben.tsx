// Welcher Kunde welche Fassung eines Berichts bekommen hat. Verschickt wird hier nichts,
// festgehalten wird, was geschehen ist (Rolle «pruefen» oder «fachverantwortung»).
import {
  AlertBanner,
  Combobox,
  DataTable,
  type DataTableColumn,
  DatePicker,
  Input,
  Select,
  ToggleGroup,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { heute, tag } from "../format";
import { Knopf } from "./Knopf";

type Daten = Schemas["Pruefberichte"];
type Bericht = Schemas["PruefberichtAus"];
type Art = Schemas["WeitergabeAus"]["art"];
type Zeile = Schemas["WeitergabeAus"] & { fassung: number };

const SPALTEN: DataTableColumn<Zeile>[] = [
  { key: "kunde", header: "Kunde", mobile: "primary", cell: (w) => w.empfaenger },
  { key: "fassung", header: "Fassung", cell: (w) => `Fassung ${w.fassung}` },
  { key: "art", header: "Was", cell: (w) => (w.art === "weitergegeben" ? "weitergegeben" : "nicht nötig") },
  { key: "am", header: "Tag", cell: (w) => tag(w.am) },
  { key: "bemerkung", header: "Bemerkung", cell: (w) => w.bemerkung ?? "–" },
  { key: "wer", header: "Eingetragen von", mobile: "hidden", cell: (w) => w.erfasst_von },
];

function Eintragen({ freigegebene }: { freigegebene: Bericht[] }) {
  const pruefen = useRolle("pruefen");
  const fach = useRolle("fachverantwortung");
  const darf = pruefen.darf || fach.darf;
  const kunden = useAbfrage(lesen("/api/kunden"));
  const [berichtId, setBerichtId] = useState(freigegebene[0].id);
  const [kunde, setKunde] = useState("");
  const [art, setArt] = useState<Art>("weitergegeben");
  const [am, setAm] = useState(heute);
  const [bemerkung, setBemerkung] = useState("");
  const eintragen = useAusloesen(() =>
    anfrage("post", "/api/pruefberichte/{bericht_id}/weitergaben", {
      pfad: { bericht_id: berichtId },
      inhalt: { empfaenger: kunde.trim(), art, am, bemerkung: bemerkung.trim() || null },
    }),
  );
  const fehlt =
    kunde.trim() === ""
      ? "Zuerst den Kunden angeben"
      : art === "nicht_noetig" && bemerkung.trim() === ""
        ? "Bitte angeben, warum der Kunde diese Fassung nicht braucht"
        : undefined;
  const grund = darf ? fehlt : pruefen.grund;
  return (
    <form
      className="flex flex-col gap-3"
      aria-label="Weitergabe eintragen"
      onSubmit={(e) => {
        e.preventDefault();
        if (grund) return;
        eintragen.mutate(undefined, {
          onSuccess: () => {
            setKunde("");
            setBemerkung("");
            setArt("weitergegeben");
          },
        });
      }}
    >
      <ToggleGroup<Art>
        aria-label="Was ist geschehen?"
        size="sm"
        className="w-fit"
        value={art}
        onChange={setArt}
        options={[
          { value: "weitergegeben", label: "Weitergegeben" },
          { value: "nicht_noetig", label: "Nicht nötig" },
        ]}
      />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Combobox label="Kunde" value={kunde} onChange={setKunde} options={kunden.data ?? []} disabled={!darf} />
        <Select label="Fassung" value={berichtId} disabled={!darf} onChange={(e) => setBerichtId(Number(e.target.value))}>
          {freigegebene.map((b) => (
            <option key={b.id} value={b.id}>
              Fassung {b.nummer}
            </option>
          ))}
        </Select>
        <DatePicker label="Tag" value={am} max={heute()} onChange={setAm} disabled={!darf} />
        <Input
          label={art === "nicht_noetig" ? "Warum nicht nötig?" : "Bemerkung"}
          value={bemerkung}
          maxLength={500}
          disabled={!darf}
          onChange={(e) => setBemerkung(e.target.value)}
        />
      </div>
      <div>
        <Knopf
          type="submit"
          size="sm"
          variant="secondary"
          pending={eintragen.isPending}
          disabled={grund !== undefined}
          disabledReason={grund}
          fehler={eintragen.error?.message}
        >
          Eintragen
        </Knopf>
      </div>
    </form>
  );
}

export function Weitergaben({ d }: { d: Daten }) {
  const freigegebene = d.berichte.filter((b) => b.stand === "freigegeben");
  if (freigegebene.length === 0) return null;
  const zeilen = d.berichte.flatMap((b) => b.weitergaben.map((w) => ({ ...w, fassung: b.nummer })));
  return (
    <section className="flex flex-col gap-3 border-t border-subtle pt-4" aria-label="Weitergabe an Kunden">
      <h3 className="font-semibold">Weitergabe an Kunden</h3>
      {d.ausstehend.length > 0 ? (
        <AlertBanner tone="warning">
          Fassung {d.ausstehend[0].gilt} fehlt noch:{" "}
          {d.ausstehend.map((a) => `${a.empfaenger} (${a.hat ? `hat Fassung ${a.hat}` : "hat keine"})`).join(", ")}
        </AlertBanner>
      ) : null}
      {zeilen.length > 0 ? (
        <DataTable<Zeile>
          caption="Weitergaben"
          hideCaption
          density="compact"
          rows={zeilen}
          rowKey={(w) => w.id}
          columns={SPALTEN}
          paginated={false}
          columnSettings={false}
        />
      ) : (
        <p className="text-sm text-muted">Noch an niemanden weitergegeben. Hier steht, wer welche Fassung bekommen hat.</p>
      )}
      {/* Eine neue Fassung stellt das Formular neu auf, mit ihr als Vorgabe */}
      <Eintragen key={freigegebene[0].id} freigegebene={freigegebene} />
    </section>
  );
}
