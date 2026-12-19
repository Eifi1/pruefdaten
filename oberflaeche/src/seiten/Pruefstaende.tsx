// Simulierte Prüfstände: einen Lastzyklus anstossen und zusehen, wie er seinen Weg geht.
// Nur in der Entwicklung, die Navigation zeigt die Seite sonst nicht.
import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Checkbox,
  NumberField,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
  ToggleGroup,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { type Simulation, type SimulierterPruefstand, useHalteAn, useSimulation, useStosseAn } from "../api/simulation";
import { ganz } from "../format";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

/** Störfälle, die einen neuen Lastzyklus schreiben: Nur sie gehen in einem neuen oder
 *  durchlaufenden Dauerlauf und können mitten darin beginnen. */
const NEU_MOEGLICH = new Set(["normal", "regelabweichung", "kanal-fehlt", "abbruch"]);
const GEPLANT = 20;

type Umfang = "einzeln" | "ende";

function Anstoss({ sim }: { sim: Simulation }) {
  const [pruefstand, setPruefstand] = useState(sim.pruefstaende[0]?.name ?? "");
  const [stoerfall, setStoerfall] = useState("normal");
  const [stoerfallAb, setStoerfallAb] = useState<number | null>(null);
  const [sekunden, setSekunden] = useState(20);
  const [pauseS, setPauseS] = useState(10);
  const [anzahl, setAnzahl] = useState(1);
  const [neu, setNeu] = useState(false);
  const [geplant, setGeplant] = useState(GEPLANT);
  // Solange niemand wählt: Ein neuer Dauerlauf läuft durch, sonst ein einzelner Lastzyklus
  const [umfangGewaehlt, setUmfang] = useState<Umfang | null>(null);
  const stosseAn = useStosseAn();

  const stand = sim.pruefstaende.find((p) => p.name === pruefstand);
  const erlaubt = stand?.stoerfaelle ?? [];
  const fall = erlaubt.includes(stoerfall) ? stoerfall : (erlaubt[0] ?? "normal");
  const neuerLastzyklus = NEU_MOEGLICH.has(fall);
  const einzeln = !neuerLastzyklus && fall !== "fremd";
  const neuerLauf = neu && neuerLastzyklus;
  const umfang: Umfang = !neuerLastzyklus ? "einzeln" : (umfangGewaehlt ?? (neuerLauf ? "ende" : "einzeln"));

  // Wie weit ein durchlaufender Dauerlauf geht
  const bisher = neuerLauf ? 0 : (stand?.letzter_lastzyklus ?? 0);
  const laenge = neuerLauf ? geplant : (stand?.lastzyklen_geplant ?? GEPLANT);
  const mehrere = umfang === "ende" ? laenge - bisher > 1 : !einzeln && anzahl > 1;
  const ab = neuerLastzyklus && fall !== "normal" && mehrere ? stoerfallAb : null;
  const ergebnis = stosseAn.data;

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Lastzyklen anstossen</CardTitle>
        <CardDescription>
          Der Prüfstand schreibt Lastzyklen wie ein Messprogramm: in Stücken, zuerst unter vorläufigem Namen. Sein
          Übergabedienst lädt jeden hoch, dann geht er den Weg wie jede andere Datei. Ein Dauerlauf kann bis zu seiner
          geplanten Länge durchlaufen, mit Pausen dazwischen, und lässt sich jederzeit anhalten.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select label="Prüfstand" value={pruefstand} onChange={(e) => setPruefstand(e.target.value)}>
            {sim.pruefstaende.map((p) => (
              <option key={p.name} value={p.name}>
                {p.name}
                {p.programm ? ` (${p.programm})` : " (fremdes Programm)"}
              </option>
            ))}
          </Select>
          <Select label="Störfall" value={fall} onChange={(e) => setStoerfall(e.target.value)} hint={sim.stoerfaelle[fall]}>
            {erlaubt.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
          <NumberField
            label="Dauer je Lastzyklus"
            value={sekunden}
            onCommit={(wert) => setSekunden(wert)}
            min={0}
            max={600}
            digits={0}
            unit="s"
          />
          <NumberField
            label="Pause dazwischen"
            value={pauseS}
            onCommit={(wert) => setPauseS(wert)}
            min={0}
            max={3600}
            digits={0}
            unit="s"
            disabledReason={mehrere ? undefined : "Nur zwischen mehreren Lastzyklen"}
          />
        </div>
        <Checkbox
          label="Neuen Dauerlauf beginnen"
          description="Ein neuer Versuch, der wieder bei Lastzyklus 1 beginnt"
          checked={neuerLauf}
          disabled={!neuerLastzyklus}
          onChange={(e) => setNeu(e.target.checked)}
        />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <ToggleGroup<Umfang>
            label="Umfang"
            labelPlacement="above"
            value={umfang}
            onChange={setUmfang}
            disabledReason={neuerLastzyklus ? undefined : "Dieser Störfall betrifft nur einen Lastzyklus"}
            options={[
              { value: "einzeln", label: "Anzahl" },
              { value: "ende", label: "bis zum Ende" },
            ]}
          />
          {umfang === "einzeln" ? (
            <NumberField
              label="Anzahl"
              value={einzeln ? 1 : anzahl}
              onCommit={(wert) => setAnzahl(wert)}
              min={1}
              max={1000}
              digits={0}
              disabledReason={einzeln ? "Betrifft den letzten Lastzyklus" : undefined}
            />
          ) : (
            <p className="self-end pb-2 text-sm text-muted">
              {laenge - bisher > 0
                ? `Lastzyklus ${ganz(bisher + 1)} bis ${ganz(laenge)}, ${ganz(laenge - bisher)} insgesamt`
                : `${stand?.versuch ?? "Der Dauerlauf"} hat schon alle ${ganz(laenge)} Lastzyklen`}
            </p>
          )}
          {neuerLauf ? (
            <NumberField
              label="Geplante Lastzyklen"
              hint="Steht im Kopf jeder Datei, die Überwachung misst den Fortschritt daran"
              value={geplant}
              onCommit={(wert) => setGeplant(wert)}
              min={1}
              max={1000}
              digits={0}
            />
          ) : null}
          {neuerLastzyklus && fall !== "normal" ? (
            <NumberField
              nullable
              label="Störfall ab Lastzyklus"
              hint="Leer: von Anfang an"
              value={ab}
              onCommit={(wert) => setStoerfallAb(wert)}
              min={1}
              max={1000}
              digits={0}
              disabledReason={mehrere ? undefined : "Nur in einem Lauf über mehrere Lastzyklen"}
            />
          ) : null}
        </div>
        <div>
          <Button
            pending={stosseAn.isPending}
            disabled={!stand}
            disabledReason={stand?.schreibt ? `${stand.name} schreibt schon ${stand.schreibt}` : undefined}
            onClick={() =>
              stosseAn.mutate({
                pruefstand,
                stoerfall: fall,
                stoerfall_ab: ab,
                anzahl: einzeln ? 1 : anzahl,
                bis_zum_ende: umfang === "ende",
                sekunden,
                pause_s: pauseS,
                neuer_dauerlauf: neuerLauf,
                lastzyklen_geplant: geplant,
              })
            }
          >
            Schreiben lassen
          </Button>
        </div>
        {stosseAn.error ? <AlertBanner tone="danger">{stosseAn.error.message}</AlertBanner> : null}
        {ergebnis ? (
          <AlertBanner tone="success">
            {ergebnis.pruefstand} schreibt{" "}
            {ergebnis.lastzyklen.length === 1
              ? `Lastzyklus ${ergebnis.lastzyklen[0]}`
              : `die Lastzyklen ${ergebnis.lastzyklen[0]} bis ${ergebnis.lastzyklen.at(-1)}`}
            {ergebnis.versuch ? ` von ${ergebnis.versuch}` : ""}. Den Weg zeigen <Verweis zu="/">Stand</Verweis> und{" "}
            <Verweis zu={`/dateien?pruefstand=${ergebnis.pruefstand}`}>Dateien</Verweis>, sobald der Übergabedienst
            die erste fertige Datei hochgeladen hat.
          </AlertBanner>
        ) : null}
      </CardContent>
    </Card>
  );
}

function Lauf({ p }: { p: SimulierterPruefstand }) {
  const halteAn = useHalteAn();
  if (p.schreibt === null) return <>–</>;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <span>
        {p.schreibt}
        {p.laeuft_bis ? <span className="text-muted">, läuft bis Lastzyklus {ganz(p.laeuft_bis)}</span> : null}
      </span>
      {p.laeuft_bis ? (
        <Button
          size="sm"
          variant="secondary"
          pending={halteAn.isPending}
          disabledReason={p.haelt_an ? "Hält nach dem laufenden Lastzyklus an" : undefined}
          onClick={() => halteAn.mutate(p.name)}
        >
          {p.haelt_an ? "Hält an …" : "Anhalten"}
        </Button>
      ) : null}
      {halteAn.error ? <span className="text-danger">{halteAn.error.message}</span> : null}
    </div>
  );
}

export function Pruefstaende() {
  const sim = useSimulation();
  return (
    <Seite
      titel="Prüfstände"
      beschreibung="Simuliert, nur in der Entwicklung. Jeder hat seinen Übergabedienst, der alle fünf Sekunden läuft."
    >
      {sim.data === undefined ? null : sim.data === null ? (
        <AlertBanner tone="info">
          Hier laufen keine simulierten Prüfstände. Es gibt sie nur in der Entwicklung (make entwicklung).
        </AlertBanner>
      ) : (
        <>
          <Anstoss sim={sim.data} />
          <Card>
            <CardContent className="pt-6">
              <Table density="compact" aria-label="Simulierte Prüfstände">
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Prüfstand</TableHeaderCell>
                    <TableHeaderCell>Messprogramm</TableHeaderCell>
                    <TableHeaderCell>Versuch</TableHeaderCell>
                    <TableHeaderCell numeric>Letzter Lastzyklus</TableHeaderCell>
                    <TableHeaderCell>Schreibt gerade</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {sim.data.pruefstaende.map((p) => (
                    <TableRow key={p.name}>
                      <TableCell>{p.name}</TableCell>
                      <TableCell>{p.programm ?? "fremdes Programm"}</TableCell>
                      <TableCell>{p.versuch ?? "–"}</TableCell>
                      <TableCell numeric>
                        {p.letzter_lastzyklus === null
                          ? "–"
                          : `${ganz(p.letzter_lastzyklus)}${p.lastzyklen_geplant ? ` von ${ganz(p.lastzyklen_geplant)}` : ""}`}
                      </TableCell>
                      <TableCell>
                        <Lauf p={p} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </Seite>
  );
}
