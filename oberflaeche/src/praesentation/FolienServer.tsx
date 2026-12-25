// Folien zur Hardware: welche Maschine was trägt, und was bei wie vielen Prüfständen anfällt.
import { SliderField } from "@eifi1/ui-kit";
import { useState } from "react";

import { dauer, ganz, groesse } from "../format";
import { type FolienDaten, Kachel, Satz, Tabelle, Zahlen } from "./Bausteine";
import { nachbarn } from "./graph";
import { Erklaerbild } from "./Schaubild";
import { AUSSTATTUNG, bedarf, SERVER } from "./server";

export function Maschinen() {
  return (
    <>
      <Satz>
        Jede Aufgabe braucht andere Hardware: der Speicher viele Platten, die Berechnung Prozessorkerne, die Datenbank
        schnelle Platten und Arbeitsspeicher. Darum lassen sie sich auf eigene Server verteilen.
      </Satz>
      <Erklaerbild graph={SERVER} name="Server und ihre Aufgaben" beginn="rechnen" hebe={nachbarn} />
      <p className="text-muted">
        So sähe es in einem Betrieb aus. In diesem Übungsprojekt laufen alle Dienste auf einem einzigen Rechner, als
        Prozesse oder in Containern. Verteilen lassen sie sich über ihre Adressen, ohne Änderung am Programm.
      </p>
    </>
  );
}

export function Auslegung({ stand }: FolienDaten) {
  const [pruefstaende, setPruefstaende] = useState(10);
  const [megabyte, setMegabyte] = useState(1);
  const [takt, setTakt] = useState(30);
  const b = bedarf(pruefstaende, megabyte, takt);
  return (
    <>
      <Satz>Wie viel die Server aushalten müssen, folgt aus drei Zahlen. Gerechnet ist mit Betrieb rund um die Uhr.</Satz>
      <div className="grid gap-6 md:grid-cols-3">
        <SliderField label="Prüfstände" value={pruefstaende} onChange={setPruefstaende} min={1} max={100} step={1} digits={0} />
        <SliderField label="Grösse einer Messdatei" unit="MB" value={megabyte} onChange={setMegabyte} min={1} max={500} step={1} />
        <SliderField label="Eine Messdatei alle" unit="s" value={takt} onChange={setTakt} min={10} max={3600} step={10} digits={0} />
      </div>
      <Zahlen
        werte={[
          ["Messdateien am Tag", ganz(b.dateienJeTag)],
          ["Rohdaten am Tag", groesse(b.byteJeTag)],
          ["Speicherserver je Jahr, ohne Spiegel", groesse(b.byteJeJahr)],
          ["Platte je Messrechner für 14 Tage", groesse(b.byteJeMessrechner)],
        ]}
      />
      <Tabelle
        name="Ausstattung der Server"
        kopf={["Maschine", "trägt", "es zählt", "Annahme zum Anfangen", "fällt sie aus"]}
        zeilen={AUSSTATTUNG.map((a) => [a.maschine, a.traegt, a.zaehlt, a.beginn, a.ausfall])}
      />
      <Kachel titel="Woher die Zahlen kommen">
        <p>
          Gemessen an den simulierten Dateien: 0.2 bis 1.8 MB je Lastzyklus von 20 s, höchstens 0.05 s Prozessorzeit
          je Untersuchung. Das ergäbe hier {dauer(b.cpuSekundenJeTag * 1000)} Rechenzeit am Tag, dazu kommt der Start
          jedes Laufs, und grössere Dateien brauchen mehr.
          {stand ? ` Zurzeit liegen hier ${groesse(stand.belegt_byte)} im Speicher.` : ""} Die Ausstattung ist eine
          Annahme: Vor einem Betrieb gehört ein Lasttest mit echten Dateigrössen dazu.
        </p>
      </Kachel>
    </>
  );
}
