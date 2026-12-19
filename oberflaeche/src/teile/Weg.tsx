// Der Weg einer Messdatei: auf ihrer Seite ganz, in der Liste als Punkte mit ein paar Worten.
import { Card, CardContent, CardDescription, CardHeader, CardTitle, ProcessSteps } from "@eifi1/ui-kit";

import type { Schemas } from "../api/client";
import { dauer } from "../format";
import { kurz, wegDerDatei, type Schritt } from "./weg";

/** Ein Satz über dem Weg: wo er anhielt oder wie lange er bis zur Freigabe brauchte. */
function zusammenfassung(d: Schemas["Dateidetail"], schritte: Schritt[]): string | null {
  const zustand = (key: Schritt["key"]) => schritte.find((s) => s.key === key)?.state;
  const rueckweg = zustand("quittung") === "done" ? "" : " Offen ist der Rückweg zum Messrechner.";
  if (schritte.some((s) => s.state === "halted")) {
    return `${kurz(d, schritte)[0].toUpperCase()}${kurz(d, schritte).slice(1)}.${
      d.weg.quittiert_am ? " Die Datei liegt sicher im Speicher, darum gilt die Quittung trotzdem." : ""
    }`;
  }
  const hochgeladen = d.fassungen_liste.find((f) => f.gueltig)?.hochgeladen_am;
  if (d.weg.sichtbar_seit && hochgeladen) {
    const ms = new Date(d.weg.sichtbar_seit).getTime() - new Date(hochgeladen).getTime();
    return `Vom Hochladen bis zur Freigabe ${dauer(ms)}.${rueckweg}`;
  }
  return null;
}

export function WegDerDatei({ d, kennwerte }: { d: Schemas["Dateidetail"]; kennwerte?: Schemas["KennwerteAus"] }) {
  const schritte = wegDerDatei(d, kennwerte);
  const satz = zusammenfassung(d, schritte);
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Weg der Datei</CardTitle>
        {satz ? <CardDescription>{satz}</CardDescription> : null}
      </CardHeader>
      <CardContent>
        <ProcessSteps aria-label={`Weg von ${d.name}`} steps={schritte} />
      </CardContent>
    </Card>
  );
}

export function WegPunkte({ z }: { z: Schemas["Dateizeile"] }) {
  const schritte = wegDerDatei(z);
  return (
    <span className="inline-flex items-center gap-2">
      <ProcessSteps variant="dots" aria-label={`Weg von ${z.name}`} steps={schritte} />
      <span className="text-sm text-muted">{kurz(z, schritte)}</span>
    </span>
  );
}
