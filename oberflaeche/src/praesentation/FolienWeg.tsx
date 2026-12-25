// Folien vom Prüfstand bis in den Speicher: Anfang, Ursprung, Architektur, Weg, Übergabe, Ablage.
import { Button } from "@eifi1/ui-kit";
import { useState } from "react";

import { ganz, groesse } from "../format";
import { Verweis } from "../teile/Verweis";
import { ARCHITEKTUR, WEGSCHRITTE } from "./architektur";
import { Fest, type FolienDaten, Kachel, Satz, Schrittwahl, Tabelle, Zahlen } from "./Bausteine";
import { nachbarn } from "./graph";
import { Erklaerbild, Schaubild } from "./Schaubild";

export function Anfang({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Ein Prüfstand belastet ein Bauteil über Tage. Alle paar Minuten entsteht dabei eine Messdatei. Diese
        Anwendung bringt sie sicher vom Messrechner in den Speicher, rechnet daraus Kennwerte und zeigt sie dem Labor.
      </Satz>
      <Zahlen
        werte={[
          ["Messdateien im Speicher", ganz(stand?.weg.im_speicher)],
          ["belegt", stand ? groesse(stand.belegt_byte) : "–"],
          ["ausgewertet", ganz(stand?.weg.gerechnet)],
          ["in Quarantäne", stand ? ganz(stand.dateien.quarantaene ?? 0) : "–"],
        ]}
      />
      <div className="grid gap-4 md:grid-cols-3">
        <Kachel titel="Nichts geht verloren">
          <p>Lokal gelöscht wird erst, wenn der Empfang quittiert und die Frist vorbei ist.</p>
        </Kachel>
        <Kachel titel="Alles ist nachvollziehbar">
          <p>Zu jedem Kennwert stehen Datei, Fassung, Prüfsumme und Version der Rechenvorschrift fest.</p>
        </Kachel>
        <Kachel titel="Rohdaten bleiben unverändert">
          <p>Kennwerte lassen sich jederzeit neu rechnen. Die Messung liegt so da, wie sie ankam.</p>
        </Kachel>
      </div>
      <p className="text-muted">
        Ein Übungsprojekt: Prüfstände, Messprogramme und Messwerte sind erfunden und werden simuliert. Die Zahlen oben
        kommen aus der laufenden Anlage.
      </p>
    </>
  );
}

const KANALNAMEN: [string, ...string[]][] = [
  ["Kraft Soll", "Kraft_Soll_N", "Force_Cmd", "F_set", "", "N"],
  ["Kraft Ist", "Kraft_Ist_N", "Force", "F", "Force.Act in kN", "N"],
  ["Weg Soll", "", "", "", "Stroke.Set", "mm"],
  ["Weg Ist", "Weg_mm", "Displacement", "s", "Stroke.Act", "mm"],
  ["Geschwindigkeit", "Geschw_mm_s", "Velocity", "", "", "mm/s"],
  ["Drehmoment Soll, Ist", "", "", "", "Torque.Set, .Act", "Nm"],
  ["Druck Soll, Ist", "", "", "", "Press.Set, .Act in MPa", "bar"],
  ["Temperatur Soll", "", "", "", "Temp.Set", "°C"],
  ["Temperatur Ist", "Temp_C", "Temperature", "T", "Temp.Act", "°C"],
  ["Feuchte Soll, Ist", "", "", "", "Humid.Set, .Act", "%"],
  ["Versuch im Dateikopf", "Versuch", "test_id", "Run", "Test", "Versuch"],
];

export function Ursprung() {
  return (
    <>
      <Satz>
        Eine Messdatei ist ein <strong>Lastzyklus</strong>, ein Abschnitt des Dauerlaufs. Vier Messprogramme schreiben
        sie im Format TDMS, jedes mit eigenen Namen, Einheiten und Abtastraten.
      </Satz>
      <Tabelle
        name="Dieselben Signale in vier Messprogrammen"
        kopf={["Signal", "P1 RigControl", "P2 TestSuite", "P3 DuraLab", "P5 AxisLab", "einheitlich in"]}
        zeilen={[
          ...KANALNAMEN.map(([signal, ...namen]) => [
            signal,
            ...namen.slice(0, -1).map((name, i) => (name ? <Fest key={i}>{name}</Fest> : "–")),
            namen.at(-1),
          ]),
          ["Abtastrate", "1000 Hz", "500 Hz", "2000 Hz", "500 Hz", "wie gemessen"],
        ]}
      />
      <p className="text-muted">
        Welcher Name was bedeutet, steht als Regel in der Datenbank und nicht im Programm. Zu sehen unter{" "}
        <Verweis zu="/regeln">Regeln</Verweis>. P4 schreibt ein fremdes Format und landet darum in der Quarantäne.
        Nicht verwechseln: Ein <strong>Schwingspiel</strong> ist eine einzelne Schleife im Signal. Davon hat ein
        Lastzyklus viele.
      </p>
    </>
  );
}

export function Architektur() {
  return (
    <>
      <Satz>
        Der Messrechner spricht nur mit dem Speicher, die Oberfläche nur mit der Schnittstelle. Ein Klick auf einen
        Knoten zeigt, was er tut und womit er verbunden ist.
      </Satz>
      <Erklaerbild graph={ARCHITEKTUR} name="Knoten und Verbindungen" beginn="speicher" hebe={nachbarn} />
    </>
  );
}

export function WegEinerDatei() {
  const [n, setN] = useState(0);
  const schritt = WEGSCHRITTE[n];
  return (
    <>
      <Schrittwahl titel={WEGSCHRITTE.map((s) => s.titel)} n={n} waehle={setN} />
      <div className="flex min-h-20 flex-wrap items-center justify-between gap-4">
        <p className="max-w-4xl flex-1 basis-80 text-lg" aria-live="polite">
          {schritt.text}
        </p>
        <Button onClick={() => setN((n + 1) % WEGSCHRITTE.length)}>
          {n + 1 < WEGSCHRITTE.length ? "Nächster Schritt" : "Von vorn"}
        </Button>
      </div>
      <Schaubild
        graph={ARCHITEKTUR}
        name={`Der Weg einer Datei, Schritt ${n + 1}: ${schritt.titel}`}
        auswahl={{ knoten: new Set(schritt.knoten), kanten: new Set(schritt.kanten) }}
      />
    </>
  );
}

export function Uebergabe({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Der Übergabedienst arbeitet in Durchläufen. Jeder Schritt steht für sich: Scheitert einer, laufen die anderen
        trotzdem, und der nächste Durchlauf versucht es wieder.
      </Satz>
      <ol className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          ["1. Fertig?", "Nur was nicht mehr .tmp heisst, gilt als fertig. Eine .tmp-Datei, die 24 Stunden ruht, wird gemeldet. Übergeben oder verwerfen entscheidet das Labor."],
          ["2. Hochladen", "SHA-256 rechnen und mitschicken. Der Speicher rechnet nach und lehnt bei einem Unterschied ab. Was er schon hat, geht nicht noch einmal hinaus."],
          ["3. Quittung", "Erst wenn die Datei verbucht ist, liegt eine Quittung für genau diese Prüfsumme bereit. Der Dienst holt sie ab."],
          ["4. Löschen", "Quittung da und Frist vorbei, in der Regel 14 Tage: Dann darf die lokale Datei weg. Ohne Quittung nie."],
        ].map(([titel, text]) => (
          <li key={titel} className="contents">
            <Kachel titel={titel}>
              <p>{text}</p>
            </Kachel>
          </li>
        ))}
      </ol>
      <Zahlen
        werte={[
          ["hochgeladen", ganz(stand?.weg.im_speicher)],
          ["quittiert", ganz(stand?.weg.quittiert)],
          ["Quittung abgeholt", ganz(stand?.weg.abgeholt)],
          ["lokal gelöscht", ganz(stand?.weg.lokal_geloescht)],
        ]}
      />
      <p className="text-muted">
        Dazu schickt der Dienst Lebenszeichen und Berichte. Schweigt ein Messrechner, steht das auf{" "}
        <Verweis zu="/">Stand</Verweis>.
      </p>
    </>
  );
}

const ABLAGE: [string, string, string][] = [
  ["rohdaten/P1/2026/03/04/P1-V001_0001.tdms", "Messrechner", "die Messdatei, unverändert, mit allen Fassungen"],
  ["quittung/<Schlüssel>/<SHA-256>.json", "Plattform", "Empfang bestätigt, für genau diesen Inhalt"],
  ["vorschau/<Schlüssel>/<Fassung>.json", "Plattform", "Hüllkurve je Signal, höchstens 2000 Abschnitte"],
  ["pruefberichte/<Versuch>/<Fassung>/…", "Plattform", "Daten, Entwurf und freigegebenes PDF"],
  ["meldungen/<Prüfstand>/<Datei>.json", "Messrechner", "eine liegen gebliebene .tmp-Datei"],
  ["entscheide/<Prüfstand>/<Datei>.json", "Plattform", "was das Labor dazu entschieden hat"],
  ["lebenszeichen/…, berichte/…", "Messrechner", "wann er zuletzt da war, was er abgeholt und gelöscht hat"],
  ["vorgaben/<Prüfstand>.json", "Plattform", "welche Kanäle Soll und Ist sind, zum Mitlesen"],
];

export function Ablage({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Der Objektspeicher ist die Wahrheit darüber, welche Messdateien es gibt. Er ist auch der Briefkasten zwischen
        Messrechner und Plattform: Beide legen ab und holen ab, keiner ruft den anderen.
      </Satz>
      <Tabelle
        name="Was unter welchem Schlüssel liegt"
        kopf={["Schlüssel", "schreibt", "Inhalt"]}
        zeilen={ABLAGE.map(([schluessel, wer, was]) => [<Fest key="s">{schluessel}</Fest>, wer, was])}
      />
      <div className="grid gap-4 md:grid-cols-2">
        <Kachel titel="Nachlieferung" unter={stand ? `${ganz(stand.weg.mehrere_fassungen)} Dateien haben mehrere Fassungen` : undefined}>
          <p>Gleicher Name, anderer Inhalt: Es entsteht eine neue Fassung. Die alte bleibt, gültig ist die neue.</p>
        </Kachel>
        <Kachel titel="Löschen" unter={stand ? `${ganz(stand.mit_loeschvermerk)} Dateien tragen einen Löschvermerk` : undefined}>
          <p>Setzt nur einen Vermerk. Die Datei lässt sich zurückholen, der Abgleich hält beides fest.</p>
        </Kachel>
      </div>
    </>
  );
}
