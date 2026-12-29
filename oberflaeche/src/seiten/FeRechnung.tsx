// Eine FE-Rechnung, während sie läuft: Fortschritt, Konvergenz je Iteration, fertige Inkremente.
import {
  AlertBanner,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  DescriptionItem,
  DescriptionList,
  ProgressBar,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useParams } from "react-router";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import { anfrage, lesen } from "../api/wege";
import { dauer, ganz, vor, zahl, zeit } from "../format";
import { anteil, enden, FE_STATUS, laeuftNoch, type Rechnung, RICHTUNG, schrittFertig, type Verlauf } from "../teile/fe";
import { Geladen } from "../teile/Geladen";
import { Knopf } from "../teile/Knopf";
import { Konvergenz } from "../teile/Konvergenz";
import { KraftWeg } from "../teile/KraftWeg";
import { Pruefkoerper } from "../teile/Pruefkoerper";
import { Seite } from "../teile/Seite";

const ZEILEN = 50;
const ENDE = {
  schritt: { wort: "Schritt fertig", ton: "success" },
  inkrement: { wort: "konvergiert", ton: "neutral" },
  verworfen: { wort: "verworfen", ton: "danger" },
} as const;

function Abbrechen({ r }: { r: Rechnung }) {
  const rolle = useRolle("pruefen");
  const abbrechen = useAusloesen(() =>
    anfrage("post", "/api/fe-rechnungen/{rechnung_id}/abbruch", { pfad: { rechnung_id: r.id } }),
  );
  if (!laeuftNoch(r)) return null;
  return (
    <Knopf
      variant="secondary"
      pending={abbrechen.isPending || r.abbruch_von !== null}
      disabled={!rolle.darf}
      disabledReason={rolle.grund}
      fehler={abbrechen.error?.message}
      onClick={() => abbrechen.mutate()}
    >
      Rechnung abbrechen
    </Knopf>
  );
}

function Fortschritt({ verlauf, jetzt }: { verlauf: Verlauf; jetzt: Date }) {
  const r = verlauf.rechnung;
  const letzte = verlauf.iterationen.at(-1);
  const { wort, ton } = FE_STATUS[r.status];
  const wo = letzte
    ? `Schritt ${letzte.schritt} von ${r.schritte}, Inkrement ${letzte.inkrement}${letzte.versuch > 1 ? ` (Versuch ${letzte.versuch})` : ""}, Iteration ${letzte.iteration}`
    : r.status === "wartet"
      ? "Wartet auf einen freien Platz"
      : `Noch keine Iteration${r.rechnet_auf ? ` (${r.rechnet_auf})` : ""}`;
  const knoten = verlauf.groesste_restkraft;
  const richtung = letzte?.restkraft_richtung ? RICHTUNG[letzte.restkraft_richtung - 1] : null;
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <CardTitle as="h2">Fortschritt</CardTitle>
          <Chip tone={ton} size="sm">
            {wort}
          </Chip>
        </div>
        <CardDescription>
          Der Balken zeigt die Zeit im Modell, nicht die restliche Rechenzeit: Werden die Inkremente kleiner, geht es
          langsamer voran.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ProgressBar
          value={Math.floor(100 * anteil(r))}
          label={wo}
          showValue
          formatValue={(wert) => `${wert} %`}
          hint={r.status === "rechnet" ? `zuletzt gemeldet ${vor(r.gemeldet_am, jetzt)}` : undefined}
          tone={r.status === "gescheitert" ? "danger" : "brand"}
        />
        <ul aria-label="Schritte" className="flex flex-wrap gap-2">
          {Array.from({ length: r.schritte }, (_, i) => i + 1).map((schritt) => {
            const fertig = schrittFertig(r, schritt);
            return (
              <li key={schritt}>
                <Chip size="sm" tone={fertig ? "success" : "neutral"}>
                  Schritt {schritt}: {fertig ? "fertig" : !laeuftNoch(r) ? "nicht fertig" : letzte?.schritt === schritt ? "rechnet" : "offen"}
                </Chip>
              </li>
            );
          })}
        </ul>
        {knoten ? (
          <p className="text-sm text-muted">
            Grösste Restkraft in der letzten Iteration: Knoten {knoten.nummer}
            {richtung ? `, Richtung ${richtung}` : ""}, bei x {zahl(knoten.x)}, y {zahl(knoten.y)}, z {zahl(knoten.z)} mm
          </p>
        ) : null}
        {r.fehler ? <AlertBanner tone="danger">{r.fehler}</AlertBanner> : null}
        {r.abbruch_von ? <p className="text-sm text-muted">Abgebrochen von {r.abbruch_von}</p> : null}
      </CardContent>
    </Card>
  );
}

function Inkremente({ verlauf }: { verlauf: Verlauf }) {
  const alle = enden(verlauf).reverse();
  if (alle.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Inkremente</CardTitle>
        <CardDescription>
          Das Jüngste zuerst{alle.length > ZEILEN ? `, die letzten ${ZEILEN} von ${ganz(alle.length)}` : ""}. Konvergiert
          ein Versuch nicht, verwirft ihn der Solver und nimmt eine kleinere Weite. Spannung und plastische Dehnung sind
          die Höchstwerte im ganzen Stab.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Inkremente">
          <TableHead>
            <TableRow>
              <TableHeaderCell numeric>Schritt</TableHeaderCell>
              <TableHeaderCell numeric>Inkrement</TableHeaderCell>
              <TableHeaderCell numeric>Versuch</TableHeaderCell>
              <TableHeaderCell>Ergebnis</TableHeaderCell>
              <TableHeaderCell numeric>Iterationen</TableHeaderCell>
              <TableHeaderCell numeric>Weite</TableHeaderCell>
              <TableHeaderCell numeric>Modellzeit</TableHeaderCell>
              <TableHeaderCell numeric>Weg in mm</TableHeaderCell>
              <TableHeaderCell numeric>Kraft in kN</TableHeaderCell>
              <TableHeaderCell numeric>Spannung in MPa</TableHeaderCell>
              <TableHeaderCell numeric>Dehnung in %</TableHeaderCell>
              <TableHeaderCell>Gemeldet</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {alle.slice(0, ZEILEN).map(({ inkrement: i, art }) => (
              <TableRow key={i.nummer}>
                <TableCell numeric>{i.schritt}</TableCell>
                <TableCell numeric>{i.inkrement}</TableCell>
                <TableCell numeric>{i.versuch}</TableCell>
                <TableCell>
                  <Chip size="xs" tone={ENDE[art].ton}>
                    {ENDE[art].wort}
                  </Chip>
                </TableCell>
                <TableCell numeric>{i.iterationen}</TableCell>
                <TableCell numeric>{zahl(i.weite)}</TableCell>
                <TableCell numeric>{zahl(i.modellzeit)}</TableCell>
                <TableCell numeric>{i.zustand ? zahl(i.zustand.weg_mm, 3) : "–"}</TableCell>
                <TableCell numeric>{i.zustand ? zahl(i.zustand.kraft_n / 1000, 3) : "–"}</TableCell>
                <TableCell numeric>{i.zustand ? ganz(Math.round(i.zustand.spannung_mpa)) : "–"}</TableCell>
                <TableCell numeric>{i.zustand ? zahl(i.zustand.dehnung_prozent, 2) : "–"}</TableCell>
                <TableCell className="whitespace-nowrap">{zeit(i.zeit)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function Angaben({ r }: { r: Rechnung }) {
  const rechenzeit = r.begonnen_am && r.beendet_am ? Date.parse(r.beendet_am) - Date.parse(r.begonnen_am) : null;
  return (
    <Card>
      <CardContent className="pt-6">
        <DescriptionList layout="cards" columns={6}>
          <DescriptionItem term="Weg">
            {zahl(r.weg_mm)} mm{r.rueckweg_mm === null ? "" : `, dann ${zahl(r.rueckweg_mm)} mm`}
          </DescriptionItem>
          <DescriptionItem term="Netz">{r.netz}</DescriptionItem>
          <DescriptionItem term="Kleinste Schrittweite">{zahl(r.kleinste_weite)}</DescriptionItem>
          <DescriptionItem term="Solver">{r.solver ?? "–"}</DescriptionItem>
          <DescriptionItem term="Rechnet auf">{r.rechnet_auf ?? "–"}</DescriptionItem>
          <DescriptionItem term="Gestartet">
            {zeit(r.angelegt_am)}, {r.angelegt_von}
          </DescriptionItem>
          <DescriptionItem term="Rechenzeit">{rechenzeit === null ? "–" : dauer(rechenzeit)}</DescriptionItem>
        </DescriptionList>
      </CardContent>
    </Card>
  );
}

export function FeRechnung() {
  const { rechnungId } = useParams();
  const abfrage = useAbfrage(lesen("/api/fe-rechnungen/{rechnung_id}", { pfad: { rechnung_id: Number(rechnungId) } }), {
    alleSekunden: 2,
  });
  const r = abfrage.data?.rechnung;
  return (
    <Seite titel={r?.name ?? "FE-Rechnung"} aktionen={r ? <Abbrechen r={r} /> : undefined}>
      <Geladen abfrage={abfrage}>
        {(verlauf) => (
          <>
            <Fortschritt verlauf={verlauf} jetzt={new Date(abfrage.dataUpdatedAt)} />
            <Card>
              <CardHeader>
                <CardTitle as="h2">Konvergenz</CardTitle>
                <CardDescription>
                  Restkraft am Knoten mit der grössten, an der mittleren Kraft gemessen, und die grösste Korrektur, am
                  grössten Verschiebungsinkrement gemessen. Waagrecht die üblichen Grenzen ({zahl(verlauf.grenze_restkraft_prozent)} %
                  und {zahl(verlauf.grenze_korrektur_prozent)} %). Der Solver lockert sie manchmal: Ob ein Inkrement
                  konvergiert ist, sagen die senkrechten Linien. Grau heisst fertig, grün ein ganzer Schritt, rot
                  verworfen. Ein Wert von genau 0 fehlt auf der logarithmischen Achse.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Konvergenz verlauf={verlauf} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle as="h2">Kraft und Weg</CardTitle>
                <CardDescription>
                  Am oberen Ende, je konvergiertem Inkrement ein Punkt. Zug ist positiv.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <KraftWeg verlauf={verlauf} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle as="h2">Verformung und Spannung</CardTitle>
                <CardDescription>
                  Eine Seitenfläche des Stabs, links eingespannt. Die Farbe zeigt die Vergleichsspannung nach von Mises,
                  je Element gemittelt. Der Höchstwert im ganzen Stab steht in der Tabelle. Gestrichelt ist die Form vor
                  der Rechnung. Der Kreis zeigt, wo die Restkraft zuletzt am grössten war, an der Stelle vor der Verformung.
                  Der Knoten kann im Inneren liegen.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Pruefkoerper verlauf={verlauf} />
              </CardContent>
            </Card>
            <Inkremente verlauf={verlauf} />
            <Angaben r={verlauf.rechnung} />
          </>
        )}
      </Geladen>
    </Seite>
  );
}
