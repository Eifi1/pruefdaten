// Folien von der Buchführung bis zum Bericht: Zustände, Untersuchung, Rechnung, Datenbank,
// Freigabe, Prüfbericht, Störungen, Nachsehen.
import { ganz } from "../format";
import { Verweis } from "../teile/Verweis";
import { Fest, type FolienDaten, Kachel, Satz, Tabelle, Zahlen } from "./Bausteine";
import { DATENBANK, ZUSTAENDE } from "./datenbank";
import { kette, nachbarn } from "./graph";
import { mitQuelltext, RECHNUNG } from "./rechnung";
import { Erklaerbild } from "./Schaubild";

export function Zustaende({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Jede Datei hat genau einen Status, und jeder Wechsel steht mit Zeit und Grund im Verlauf. Wartende Dateien sind
        einfach Zeilen in der Datenbank, eine eigene Warteschlange gibt es nicht.
      </Satz>
      <Erklaerbild graph={ZUSTAENDE} name="Status einer Datei" beginn="eingegangen" hebe={nachbarn} />
      <Zahlen
        werte={[
          ["eingegangen", stand ? ganz(stand.dateien.eingegangen ?? 0) : "–"],
          ["geprüft", stand ? ganz(stand.dateien.geprueft ?? 0) : "–"],
          ["Quarantäne", stand ? ganz(stand.dateien.quarantaene ?? 0) : "–"],
          ["abgebrochen", stand ? ganz(stand.dateien.abgebrochen ?? 0) : "–"],
        ]}
      />
    </>
  );
}

export function Untersuchung() {
  return (
    <>
      <Satz>
        Für jede wartende Datei startet ein eigener Lauf. Er arbeitet in fünf Schritten und schreibt am Ende alles oder
        nichts.
      </Satz>
      <Tabelle
        name="Die fünf Schritte der Untersuchung"
        kopf={["Schritt", "Was geschieht", "Woran er anhält"]}
        zeilen={[
          ["1. Laden", "Die gültige Fassung aus dem Speicher holen", "Speicher nicht erreichbar"],
          ["2. Erkennen", "Gruppen und Kanäle gegen die freigegebenen Regeln halten, Stammdaten aus dem Dateikopf lesen", "Keine Regel passt, Prüfstand widerspricht dem Schlüssel, Versuch fehlt"],
          ["3. Vereinheitlichen", "Kanäle umbenennen, Einheiten umrechnen: kN × 1000 → N, K − 273.15 → °C", "Unbekannte Einheit, Kanäle verschieden lang"],
          ["4. Rechnen", "Kennwerte mit der Fachlogik, dazu die Hüllkurve für die Vorschau", "Signale, mit denen sich nicht rechnen lässt"],
          ["5. Schreiben", "Versuch, Kennwerte und Status in einer Transaktion", "Datenbank nicht erreichbar"],
        ]}
      />
      <div className="grid gap-4 md:grid-cols-3">
        <Kachel titel="Stimmt die Datei nicht">
          <p>
            Sie geht mit Grund in die <Verweis zu="/quarantaene">Quarantäne</Verweis>. Ein Mensch klärt es, geraten wird
            nicht.
          </p>
        </Kachel>
        <Kachel titel="Streikt die Technik">
          <p>Drei Wiederholungen, dann ein Vermerk an der Datei. Der Status bleibt «eingegangen».</p>
        </Kachel>
        <Kachel titel="Kommt eine neue Fassung dazwischen">
          <p>Das Ergebnis wird verworfen und die neue Fassung untersucht.</p>
        </Kachel>
      </div>
    </>
  );
}

export function Rechnung({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Links die Signale, rechts die Tabellen. Ein Klick zeigt, woraus ein Kennwert entsteht und was aus einem Signal
        alles wird.
      </Satz>
      <Erklaerbild
        graph={stand ? mitQuelltext(RECHNUNG, stand.installierte_version) : RECHNUNG}
        name="Vom Signal zum Kennwert"
        beginn="kraft"
        hebe={kette}
      />
    </>
  );
}

export function Datenbank() {
  return (
    <>
      <Satz>
        Zwei Bereiche für zwei Fragen: Was geschah mit der Datei, und was kam heraus? Gezeigt sind die wichtigsten
        Tabellen. Auch Prüfstand, Versuch und Datum sind Dimensionen, sie hängen an jeder Faktentabelle.
      </Satz>
      <Erklaerbild graph={DATENBANK} name="Tabellen der Datenbank" beginn="dim_messdatei" hebe={nachbarn} />
    </>
  );
}

export function Freigabe({ stand }: FolienDaten) {
  return (
    <>
      <Satz>
        Zu einer Messdatei kann es viele Sätze Kennwerte geben: je Fassung und je Version der Rechenvorschrift einen.
        Die älteren bleiben stehen. Die Sichten wählen den einen, der gilt.
      </Satz>
      <Tabelle
        name="Welche Kennwerte gelten, ein Beispiel"
        kopf={["Fassung der Datei", "Rechenvorschrift", "Freigabe", "gilt"]}
        zeilen={[
          ["1, ersetzt", "1.0.0", "freigegeben", "nein, alte Fassung"],
          ["2, gültig", "1.0.0", "freigegeben", <strong key="ja">ja</strong>],
          ["2, gültig", "1.1.0", "noch nicht freigegeben", "nein, erst nach der Freigabe"],
        ]}
      />
      <div className="grid gap-4 md:grid-cols-3">
        <Kachel titel="1. Neue Version">
          <p>Neue Dateien werden mit ihr gerechnet. Das Labor sieht die Werte noch nicht.</p>
        </Kachel>
        <Kachel titel="2. Freigabe">
          <p>Die Fachverantwortung gibt frei. Name und Zeit bleiben in der Datenbank stehen.</p>
        </Kachel>
        <Kachel titel="3. Nachrechnen">
          <p>Nachgerechnet werden nur Dateien, die eine geänderte Rechnung betrifft. Alle anderen behalten ihre Werte.</p>
        </Kachel>
      </div>
      <p className="text-muted">
        Installiert ist Version {stand?.installierte_version ?? "–"}
        {stand ? (stand.version_freigegeben ? ", freigegeben" : ", noch nicht freigegeben") : ""}. Der Stand:{" "}
        <Verweis zu="/rechenvorschriften">Rechenvorschriften</Verweis>. Gelesen wird über <Fest>sicht_kennwerte</Fest>,{" "}
        <Fest>sicht_messdatei</Fest>, <Fest>sicht_regelguete</Fest> und <Fest>sicht_kollektiv</Fest>.
      </p>
    </>
  );
}

export function Pruefbericht() {
  return (
    <>
      <Satz>
        Sind alle geplanten Lastzyklen ausgewertet, entsteht der Entwurf des Prüfberichts. Er zeigt nur Kennwerte
        freigegebener Rechenvorschriften.
      </Satz>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Kachel titel="1. Daten" unter="daten.json">
          <p>Alle Werte des Dauerlaufs an einem Ort. Der Bericht entsteht nur daraus.</p>
        </Kachel>
        <Kachel titel="2. Satz" unter="bericht.tex">
          <p>Regelgüte, Verlauf und Kollektiv als Diagramme, am Schluss die Herkunft der Daten.</p>
        </Kachel>
        <Kachel titel="3. PDF" unter="PDF/A-3 mit den Kennwerten als CSV">
          <p>Für die Ablage auf Jahre. Wer nachrechnen will, hat die Zahlen im PDF.</p>
        </Kachel>
        <Kachel titel="4. Freigabe" unter="mit Namen">
          <p>Ändern sich danach Daten oder Rechenvorschrift, entsteht eine neue Fassung.</p>
        </Kachel>
      </div>
      <p className="text-muted">
        Zu finden auf der Seite jedes <Verweis zu="/versuche">Versuchs</Verweis>. Mehrere Dauerläufe nebeneinander stehen
        unter <Verweis zu="/vergleiche">Vergleiche</Verweis>, auch mit Freigabe und Weitergabe an Kunden.
      </p>
    </>
  );
}

export function Stoerungen() {
  return (
    <>
      <Satz>
        Jeder Schritt darf ausfallen. Der Speicher und die Buchführung wissen genug, um dort weiterzumachen, wo es
        aufhörte.
      </Satz>
      <Tabelle
        name="Störungen und ihre Folgen"
        kopf={["Schritt", "Störung", "Folge"]}
        zeilen={[
          ["Schreiben", "Messung bricht ab", "Die .tmp-Datei wird nach 24 Stunden gemeldet, das Labor entscheidet"],
          ["Hochladen", "Verbindung reisst ab", "Im Speicher ist nichts sichtbar, der nächste Durchlauf lädt neu"],
          ["Hochladen", "Inhalt unterwegs verändert", "Der Speicher lehnt ab"],
          ["Melden", "Meldung geht verloren", "Der Abgleich findet die Datei, spätestens nach 15 Minuten"],
          ["Melden", "Meldung kommt doppelt", "Verbucht wird der Stand des Speichers, das Ergebnis ist dasselbe"],
          ["Quittieren", "Quittung fehlt", "Der Abgleich schreibt sie nach, bis dahin löscht der Messrechner nichts"],
          ["Untersuchen", "Speicher oder Datenbank fällt aus", "Drei Wiederholungen, die Datei bleibt «eingegangen»"],
          ["Untersuchen", "Steuerung steht", "Die Dateien warten in der Datenbank"],
        ]}
      />
    </>
  );
}

export function Nachsehen({ stand }: FolienDaten) {
  return (
    <>
      <Satz>Alles Gezeigte läuft in dieser Anwendung und lässt sich an einer echten Datei nachprüfen.</Satz>
      <Zahlen
        werte={[
          ["im Speicher", ganz(stand?.weg.im_speicher)],
          ["erkannt", ganz(stand?.weg.erkannt)],
          ["gerechnet", ganz(stand?.weg.gerechnet)],
          ["für das Labor sichtbar", ganz(stand?.weg.sichtbar)],
        ]}
      />
      <div className="grid gap-4 md:grid-cols-2">
        <Kachel titel={<Verweis zu="/dateien">Eine Messdatei öffnen</Verweis>}>
          <p>Ihr Weg mit Zeiten, dazu Fassungen, Zeitreihe, Kollektiv und Herkunft jedes Kennwerts.</p>
        </Kachel>
        <Kachel titel={<Verweis zu="/versuche">Einen Dauerlauf ansehen</Verweis>}>
          <p>Der Verlauf jedes Kennwerts über die Lastzyklen und der Prüfbericht.</p>
        </Kachel>
        <Kachel titel={<Verweis zu="/">Den Stand verfolgen</Verweis>}>
          <p>Wie viele Dateien an welcher Station sind, live, und wo jemand hinsehen muss.</p>
        </Kachel>
        <Kachel titel={<Verweis zu="/rechenvorschriften">Den Quelltext lesen</Verweis>}>
          <p>Jede Rechenvorschrift mit Version, Freigabe und der Stelle, an der sie rechnet.</p>
        </Kachel>
      </div>
    </>
  );
}
