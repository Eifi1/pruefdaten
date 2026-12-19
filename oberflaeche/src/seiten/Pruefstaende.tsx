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
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useSimulation, useStosseAn, type Simulation } from "../api/simulation";
import { ganz } from "../format";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

const NEU_MOEGLICH = new Set(["normal", "regelabweichung", "kanal-fehlt", "abbruch"]);

function Anstoss({ sim }: { sim: Simulation }) {
  const [pruefstand, setPruefstand] = useState(sim.pruefstaende[0]?.name ?? "");
  const [stoerfall, setStoerfall] = useState("normal");
  const [sekunden, setSekunden] = useState(20);
  const [anzahl, setAnzahl] = useState(1);
  const [neu, setNeu] = useState(false);
  const stosseAn = useStosseAn();

  const stand = sim.pruefstaende.find((p) => p.name === pruefstand);
  const erlaubt = stand?.stoerfaelle ?? [];
  const fall = erlaubt.includes(stoerfall) ? stoerfall : (erlaubt[0] ?? "normal");
  const einzeln = fall === "nachlieferung" || fall === "doppelt";
  const ergebnis = stosseAn.data;

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Lastzyklus anstossen</CardTitle>
        <CardDescription>
          Der Prüfstand schreibt den nächsten Lastzyklus wie ein Messprogramm: in Stücken, zuerst unter
          vorläufigem Namen. Sein Übergabedienst lädt ihn hoch, dann geht er den Weg wie jede andere Datei.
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
            label="Anzahl"
            value={einzeln ? 1 : anzahl}
            onCommit={(wert) => setAnzahl(wert)}
            min={1}
            max={20}
            digits={0}
            disabled={einzeln}
          />
        </div>
        <Checkbox
          label="Neuen Dauerlauf beginnen"
          description="Ein neuer Versuch, der wieder bei Lastzyklus 1 beginnt"
          checked={neu && NEU_MOEGLICH.has(fall)}
          disabled={!NEU_MOEGLICH.has(fall)}
          onChange={(e) => setNeu(e.target.checked)}
        />
        <div>
          <Button
            pending={stosseAn.isPending}
            disabled={!stand || stand.schreibt !== null}
            onClick={() =>
              stosseAn.mutate({
                pruefstand,
                stoerfall: fall,
                anzahl: einzeln ? 1 : anzahl,
                sekunden,
                neuer_dauerlauf: neu && NEU_MOEGLICH.has(fall),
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
            {ergebnis.lastzyklen.length === 1 ? "Lastzyklus" : "die Lastzyklen"} {ergebnis.lastzyklen.join(", ")}
            {ergebnis.versuch ? ` von ${ergebnis.versuch}` : ""}. Den Weg zeigen <Verweis zu="/">Stand</Verweis> und{" "}
            <Verweis zu={`/dateien?pruefstand=${ergebnis.pruefstand}`}>Dateien</Verweis>, sobald der Übergabedienst
            die fertige Datei hochgeladen hat.
          </AlertBanner>
        ) : null}
      </CardContent>
    </Card>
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
                      <TableCell>{p.schreibt ?? "–"}</TableCell>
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
