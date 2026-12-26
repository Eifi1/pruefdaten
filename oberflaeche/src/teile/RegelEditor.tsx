// Eine Regel ändern oder neu vorschlagen: Grundregel eines Messprogramms oder Ausnahme für einen
// Prüfstand. Was hier entsteht, ist ein Vorschlag. Gelten tut er erst nach der Freigabe.
import { AlertBanner, Button, Checkbox, FormActions, Input, Modal, Select, Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "@eifi1/ui-kit";
import { useId, useState } from "react";

import { useAbfrage, useAusloesen } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import {
  alsAusnahme,
  alsGrundregel,
  einheitenFuer,
  type Entwurf,
  entwurfAus,
  grundregelVon,
  leererEntwurf,
  OHNE,
  unterschiedeAusnahme,
  unterschiedeGrundregel,
  WIE_REGEL,
  type Zeile,
  zeilenDerAusnahme,
} from "./regelentwurf";

type Regeln = Schemas["Regeln"];
type Messprogramm = Schemas["Messprogramm"];

export type Bearbeitung =
  | { art: "grundregel"; vorlage?: Messprogramm; gruppe?: string; kanaele?: string[] }
  | { art: "ausnahme"; programm: Messprogramm; pruefstand?: string };

const STAMMDATEN_NAMEN: Record<string, string> = {
  pruefstand: "Prüfstand",
  auftrag: "Auftrag",
  projekt: "Projekt",
  versuch_id: "Versuch",
  pruefling: "Prüfling",
  lastzyklus: "Lastzyklus",
  lastzyklen_geplant: "Geplante Lastzyklen",
  startzeit: "Startzeit",
};
const NOETIG = new Set(["pruefstand", "versuch_id"]);

function Kanaltabelle({
  zeilen,
  setze,
  regeln,
  ausnahmeVon,
}: {
  zeilen: Zeile[];
  setze: (zeilen: Zeile[]) => void;
  regeln: Regeln;
  ausnahmeVon?: Messprogramm;
}) {
  const inRegel = new Map(ausnahmeVon?.kanaele.map((k) => [k.kanal, k]) ?? []);
  const aendere = (i: number, teil: Partial<Zeile>) => setze(zeilen.map((z, j) => (j === i ? { ...z, ...teil } : z)));
  return (
    <div className="flex flex-col gap-2">
      <Table density="compact" aria-label="Kanäle">
        <TableHead>
          <TableRow>
            <TableHeaderCell>Kanal in der Datei</TableHeaderCell>
            <TableHeaderCell>Signal</TableHeaderCell>
            {ausnahmeVon ? null : <TableHeaderCell>Pflicht</TableHeaderCell>}
            <TableHeaderCell>Feste Einheit</TableHeaderCell>
            <TableHeaderCell>
              <span className="sr-only">Entfernen</span>
            </TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {zeilen.map((z, i) => {
            const geerbt = inRegel.get(z.kanal);
            const signal = z.signal === WIE_REGEL ? (geerbt?.signal ?? "") : z.signal;
            const einheiten = signal && signal !== OHNE ? einheitenFuer(signal, regeln) : [];
            const ausDerRegel = ausnahmeVon !== undefined && (inRegel.has(z.kanal) || ausnahmeVon.ohne.includes(z.kanal));
            return (
              // Die Stelle ist der Schlüssel: Ein Name kann leer oder doppelt sein, solange jemand tippt
              // oxlint-disable-next-line react/no-array-index-key
              <TableRow key={i} className="[&>td]:align-middle">
                <TableCell>
                  {ausDerRegel ? (
                    <code>{z.kanal}</code>
                  ) : (
                    <Input aria-label={`Kanal ${i + 1}`} value={z.kanal} onChange={(e) => aendere(i, { kanal: e.target.value })} />
                  )}
                </TableCell>
                <TableCell>
                  <Select aria-label={`Signal von ${z.kanal || `Kanal ${i + 1}`}`} value={z.signal} onChange={(e) => aendere(i, { signal: e.target.value, festeEinheit: "" })}>
                    {ausnahmeVon && ausDerRegel ? (
                      <option value={WIE_REGEL}>wie in der Regel{geerbt ? `: ${geerbt.signal}` : ": nicht verwenden"}</option>
                    ) : (
                      <option value={WIE_REGEL}>– wählen –</option>
                    )}
                    {regeln.zuordenbar.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                    <option value={OHNE}>nicht verwenden</option>
                  </Select>
                </TableCell>
                {ausnahmeVon ? null : (
                  <TableCell>
                    <Checkbox aria-label={`${z.kanal || `Kanal ${i + 1}`} ist Pflicht`} checked={z.pflicht} disabled={z.signal === OHNE} onChange={(e) => aendere(i, { pflicht: e.target.checked })} />
                  </TableCell>
                )}
                <TableCell>
                  <Select
                    aria-label={`Feste Einheit von ${z.kanal || `Kanal ${i + 1}`}`}
                    value={z.festeEinheit}
                    onChange={(e) => aendere(i, { festeEinheit: e.target.value })}
                    disabledReason={einheiten.length ? undefined : "Dieses Signal hat keine Einheiten zur Wahl"}
                  >
                    <option value="">aus der Datei</option>
                    {einheiten.map((einheit) => (
                      <option key={einheit} value={einheit}>
                        {einheit}
                      </option>
                    ))}
                  </Select>
                </TableCell>
                <TableCell>
                  {ausDerRegel ? null : (
                    <Button size="sm" variant="ghost" onClick={() => setze(zeilen.filter((_, j) => j !== i))}>
                      Entfernen
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <div>
        <Button size="sm" variant="secondary" onClick={() => setze([...zeilen, { kanal: "", signal: WIE_REGEL, pflicht: false, festeEinheit: "" }])}>
          Kanal hinzufügen
        </Button>
      </div>
    </div>
  );
}

function Aenderungen({ saetze }: { saetze: string[] }) {
  return (
    <section aria-label="Was sich ändert" className="rounded-control border border-subtle p-3 text-sm">
      <h3 className="mb-1 font-semibold text-primary">Was sich ändert</h3>
      {saetze.length ? (
        <ul className="list-disc pl-5">
          {saetze.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">Noch nichts.</p>
      )}
    </section>
  );
}

export function RegelEditor({ bearbeitung, regeln, onClose }: { bearbeitung: Bearbeitung; regeln: Regeln; onClose: () => void }) {
  const titelId = useId();
  const [bemerkung, setBemerkung] = useState("");
  const [entwurf, setEntwurf] = useState<Entwurf>(() => {
    if (bearbeitung.art !== "grundregel") return leererEntwurf(regeln.stammdaten);
    if (bearbeitung.vorlage) return entwurfAus(bearbeitung.vorlage, regeln.stammdaten);
    const neu = leererEntwurf(regeln.stammdaten);
    return {
      ...neu,
      gruppe: bearbeitung.gruppe ?? "",
      zeilen: (bearbeitung.kanaele ?? []).map((kanal) => ({ kanal, signal: WIE_REGEL, pflicht: false, festeEinheit: "" })),
    };
  });
  const bestehend = bearbeitung.art === "ausnahme" ? bearbeitung.programm.ausnahmen.find((a) => a.pruefstand === bearbeitung.pruefstand) : undefined;
  const [pruefstand, setPruefstand] = useState(bearbeitung.art === "ausnahme" ? (bearbeitung.pruefstand ?? "") : "");
  const [ausnahmeZeilen, setAusnahmeZeilen] = useState<Zeile[]>(() =>
    bearbeitung.art === "ausnahme" ? zeilenDerAusnahme(bearbeitung.programm, bestehend) : [],
  );
  const pruefstaende = useAbfrage(bearbeitung.art === "ausnahme" ? lesen("/api/pruefstaende") : null);

  const vorschlagen = useAusloesen((inhalt: Schemas["VorschlagEin"]) =>
    anfrage("post", "/api/regeln/vorschlaege", { inhalt }),
  );

  let inhalt: Schemas["VorschlagEin"];
  let saetze: string[];
  let titel: string;
  if (bearbeitung.art === "grundregel") {
    const grundregel = alsGrundregel(entwurf);
    const name = bearbeitung.vorlage?.name ?? entwurf.name.trim();
    inhalt = { messprogramm: name, pruefstand: null, grundregel, bemerkung: bemerkung || null };
    saetze = unterschiedeGrundregel(bearbeitung.vorlage ? grundregelVon(bearbeitung.vorlage) : undefined, grundregel);
    titel = bearbeitung.vorlage ? `Regel von ${bearbeitung.vorlage.name} ändern` : "Neues Messprogramm";
  } else {
    const ausnahme = alsAusnahme(bearbeitung.programm, ausnahmeZeilen);
    const vorher = bestehend ? { kanaele: bestehend.kanaele, ohne: bestehend.ohne, feste_einheiten: bestehend.feste_einheiten } : undefined;
    inhalt = { messprogramm: bearbeitung.programm.name, pruefstand: pruefstand || null, ausnahme, bemerkung: bemerkung || null };
    saetze = unterschiedeAusnahme(vorher, ausnahme).filter((s) => s !== "Neue Ausnahme");
    titel = bearbeitung.pruefstand
      ? `Ausnahme von ${bearbeitung.programm.name} an ${bearbeitung.pruefstand} ändern`
      : `Ausnahme von ${bearbeitung.programm.name} für einen Prüfstand`;
  }
  const gruende = vorschlagen.error?.message.split("; ") ?? [];
  const fehlt =
    bearbeitung.art === "grundregel" && !bearbeitung.vorlage && !entwurf.name.trim()
      ? "Der Name des Messprogramms fehlt"
      : bearbeitung.art === "ausnahme" && !pruefstand
        ? "Welcher Prüfstand?"
        : saetze.length === 0
          ? "Der Vorschlag ändert nichts"
          : undefined;

  return (
    <Modal open onClose={onClose} size="2xl" labelledBy={titelId} className="flex flex-col gap-4">
      <h2 id={titelId} className="text-lg font-semibold text-primary">
        {titel}
      </h2>
      <p className="text-sm text-muted">
        Das wird ein Vorschlag. Ihn lässt sich an den letzten Dateien ansehen, gelten tut er erst nach der Freigabe durch die Fachverantwortung.
      </p>
      {bearbeitung.art === "grundregel" ? (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {bearbeitung.vorlage ? null : (
              <Input label="Messprogramm" value={entwurf.name} onChange={(e) => setEntwurf({ ...entwurf, name: e.target.value })} />
            )}
            <Input
              label="Gruppe in der Datei"
              hint="Erkannt wird an der Gruppe und den Pflichtkanälen"
              value={entwurf.gruppe}
              onChange={(e) => setEntwurf({ ...entwurf, gruppe: e.target.value })}
            />
            <Input
              label="Einheit steht in"
              hint="Eigenschaft des Kanals. Leer: Die Datei nennt keine Einheiten."
              value={entwurf.einheit}
              onChange={(e) => setEntwurf({ ...entwurf, einheit: e.target.value })}
            />
          </div>
          <Kanaltabelle zeilen={entwurf.zeilen} setze={(zeilen) => setEntwurf({ ...entwurf, zeilen })} regeln={regeln} />
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-semibold text-primary">Im Dateikopf</legend>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {regeln.stammdaten.map((s) => (
                <Input
                  key={s}
                  label={`${STAMMDATEN_NAMEN[s] ?? s}${NOETIG.has(s) ? " (nötig)" : ""}`}
                  value={entwurf.stammdaten[s] ?? ""}
                  onChange={(e) => setEntwurf({ ...entwurf, stammdaten: { ...entwurf.stammdaten, [s]: e.target.value } })}
                />
              ))}
            </div>
          </fieldset>
        </>
      ) : (
        <>
          {bearbeitung.pruefstand ? null : (
            <div className="max-w-xs">
              <Select label="Prüfstand" value={pruefstand} onChange={(e) => setPruefstand(e.target.value)}>
                <option value="">– wählen –</option>
                {(pruefstaende.data ?? [])
                  .filter((p) => !bearbeitung.programm.ausnahmen.some((a) => a.pruefstand === p.name))
                  .map((p) => (
                    <option key={p.name} value={p.name}>
                      {p.name}
                    </option>
                  ))}
              </Select>
            </div>
          )}
          <Kanaltabelle zeilen={ausnahmeZeilen} setze={setAusnahmeZeilen} regeln={regeln} ausnahmeVon={bearbeitung.programm} />
        </>
      )}
      <Input label="Bemerkung" hint="Warum, für die Freigabe und den Verlauf" value={bemerkung} onChange={(e) => setBemerkung(e.target.value)} />
      <Aenderungen saetze={saetze} />
      {gruende.length ? (
        <AlertBanner tone="danger">
          So kann die Regel nicht gelten:
          <ul className="list-disc pl-5">
            {gruende.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </AlertBanner>
      ) : null}
      <FormActions
        onCancel={onClose}
        onSubmit={() => vorschlagen.mutate(inhalt, { onSuccess: onClose })}
        submitLabel="Vorschlagen"
        pending={vorschlagen.isPending}
        submitDisabledReason={fehlt}
      />
    </Modal>
  );
}
