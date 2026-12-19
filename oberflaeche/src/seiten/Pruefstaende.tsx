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
import { type ReactNode, useState } from "react";

import { type Simulation, type SimulierterPruefstand, useHalteAn, useSimulation, useStosseAn } from "../api/simulation";
import { dauer, ganz } from "../format";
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

  // Was geschrieben wird, in einem Satz, und wie lange es dauert
  const von = bisher + 1;
  const bis = umfang === "ende" ? laenge : bisher + (einzeln ? 1 : anzahl);
  const stueck = einzeln ? 1 : Math.max(bis - bisher, 0);
  const dauertMs = (stueck * sekunden + Math.max(stueck - 1, 0) * (mehrere ? pauseS : 0)) * 1000;
  const was =
    fall === "fremd"
      ? `${stueck} ${stueck === 1 ? "fremde Datei" : "fremde Dateien"}`
      : einzeln
        ? `den letzten Lastzyklus (${fall})`
        : stueck === 1
          ? `Lastzyklus ${ganz(von)}`
          : `Lastzyklus ${ganz(von)} bis ${ganz(bis)}`;
  const zusammenfassung = [
    `${pruefstand} schreibt ${was}${neuerLauf ? " eines neuen Dauerlaufs" : ""}`,
    neuerLastzyklus && fall !== "normal" ? (ab ? `${fall} ab Lastzyklus ${ganz(ab)}` : fall) : null,
    `dauert etwa ${dauer(dauertMs)}`,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Lastzyklen anstossen</CardTitle>
        <CardDescription>
          Der Prüfstand schreibt wie ein Messprogramm: in Stücken, zuerst unter vorläufigem Namen. Sein Übergabedienst
          lädt jeden fertigen Lastzyklus hoch, dann geht er den Weg wie jede andere Datei.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <div className="grid gap-x-6 gap-y-5 md:grid-cols-3">
          <Abschnitt titel="Was">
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
          </Abschnitt>
          <Abschnitt titel="Wie viel">
            <Checkbox
              label="Neuen Dauerlauf beginnen"
              description="Ein neuer Versuch, ab Lastzyklus 1"
              checked={neuerLauf}
              disabled={!neuerLastzyklus}
              onChange={(e) => setNeu(e.target.checked)}
            />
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
            <ToggleGroup<Umfang>
              label="Umfang"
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
              <p className="text-sm text-muted">
                {laenge - bisher > 0
                  ? `Lastzyklus ${ganz(bisher + 1)} bis ${ganz(laenge)}, ${ganz(laenge - bisher)} insgesamt`
                  : `${stand?.versuch ?? "Der Dauerlauf"} hat schon alle ${ganz(laenge)} Lastzyklen`}
              </p>
            )}
          </Abschnitt>
          <Abschnitt titel="Wie schnell">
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
          </Abschnitt>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-subtle pt-4">
          <p className="text-sm text-muted">{stueck > 0 ? zusammenfassung : "Nichts zu schreiben"}</p>
          <Button
            variant="accent"
            pending={stosseAn.isPending}
            disabled={!stand || stueck < 1}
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

/** Eine Spalte des Formulars mit Überschrift, für Bildschirmleser als Gruppe. */
function Abschnitt({ titel, children }: { titel: string; children: ReactNode }) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-3">
      <legend className="mb-3 text-sm font-semibold text-primary">{titel}</legend>
      {children}
    </fieldset>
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
