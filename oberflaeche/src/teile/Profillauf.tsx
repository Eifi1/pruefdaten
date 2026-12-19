// Profillaufüberwachung: wie ein Dauerlauf steht. Auf «Stand» kurz für jeden, der läuft oder
// stockt, auf der Seite des Versuchs ganz, mit den Lastzyklen ausserhalb der Grenzen.
import {
  AlertBanner,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  type ChipTone,
  ProgressBar,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import type { Schemas } from "../api/client";
import { dauer, ganz, vor, zahl, zeit } from "../format";
import { Verweis } from "./Verweis";
import { GrenzenPflege } from "./VersuchPflege";

type Lauf = Schemas["Profillauf"];

const ZUSTAND: Record<Lauf["zustand"], { wort: string; ton: ChipTone }> = {
  laeuft: { wort: "läuft", ton: "success" },
  stockt: { wort: "stockt", ton: "warning" },
  beendet: { wort: "beendet", ton: "neutral" },
  ruht: { wort: "ruht", ton: "neutral" },
};

export function Zustand({ lauf }: { lauf: Lauf }) {
  const { wort, ton } = ZUSTAND[lauf.zustand];
  return (
    <Chip tone={ton} size="sm">
      {wort}
    </Chip>
  );
}

/** Fortschritt über den Dauerlauf und den Lastzyklus, der gerade geschrieben wird. */
function Fortschritt({ lauf, jetzt }: { lauf: Lauf; jetzt: Date }) {
  const geplant = lauf.lastzyklen_geplant;
  const letzter = lauf.letzter_lastzyklus ?? 0;
  return (
    <div className="flex flex-col gap-3">
      {geplant ? (
        <ProgressBar
          value={Math.min(letzter, geplant)}
          max={geplant}
          label={`Lastzyklus ${ganz(letzter)} von ${ganz(geplant)}`}
          showValue
          formatValue={(wert, hoechstens) => `${Math.round((100 * wert) / hoechstens)} %`}
          hint={
            lauf.voraussichtliches_ende
              ? `voraussichtlich fertig ${zeit(lauf.voraussichtliches_ende)}`
              : undefined
          }
          tone={lauf.zustand === "stockt" ? "warning" : "brand"}
        />
      ) : (
        <p className="text-sm">
          Lastzyklus {ganz(letzter)}, die geplante Länge nennt der Dateikopf nicht.
        </p>
      )}
      {lauf.laufend ? (
        <div className="flex flex-col gap-1">
          <ProgressBar
            value={lauf.laufend.anteil === null ? undefined : Math.round(100 * lauf.laufend.anteil)}
            label={`${lauf.laufend.datei} wird geschrieben`}
            showValue={lauf.laufend.anteil !== null}
            formatValue={(wert) => `etwa ${wert} %`}
            hint={`zuletzt geschrieben ${vor(lauf.laufend.geaendert, jetzt)}`}
            tone={lauf.zustand === "stockt" || lauf.laufend.verletzt ? "warning" : "brand"}
            size="sm"
          />
          {lauf.laufend.regelguete.map((r) => (
            <p key={r.regelkreis} className="text-sm text-muted">
              Regelgüte bisher, {r.regelkreis}: R² {r.r2 === null ? "–" : zahl(r.r2)}, grösste Abweichung{" "}
              {r.abweichung_anteil === null ? "–" : `${zahl(100 * r.abweichung_anteil, 3)} %`} der Amplitude, aus{" "}
              {ganz(r.werte)} Werten
            </p>
          ))}
          {lauf.laufend.verletzt ? (
            <AlertBanner tone="warning" variant="inline">
              Der laufende Lastzyklus reisst die Grenze: {lauf.laufend.verletzt}
            </AlertBanner>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Die laufenden und stockenden Profile, für «Stand». */
export function LaufendeProfile({ laeufe, zeit: jetzt }: { laeufe: Lauf[]; zeit: string }) {
  if (laeufe.length === 0) return null;
  return (
    <Card tone={laeufe.some((l) => l.zustand === "stockt") ? "warning" : undefined}>
      <CardHeader>
        <CardTitle as="h2">Laufende Profile</CardTitle>
        <CardDescription>
          Dauerläufe, die gerade laufen oder stocken. Ein Lauf stockt, wenn drei Takte lang, mindestens
          zehn Minuten, nichts geschrieben wurde.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-6 lg:grid-cols-2">
        {laeufe.map((lauf) => (
          <section key={lauf.versuch_id} aria-label={`Profillauf ${lauf.versuch}`} className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <Verweis zu={`/versuche/${lauf.versuch_id}`}>{lauf.versuch}</Verweis>
              <span className="text-sm text-muted">auf {lauf.pruefstand}</span>
              <Zustand lauf={lauf} />
              {lauf.ueberschreitungen ? (
                <Chip tone="warning" size="sm">
                  {ganz(lauf.ueberschreitungen)} ausserhalb der Grenzen
                </Chip>
              ) : null}
            </div>
            <Fortschritt lauf={lauf} jetzt={new Date(jetzt)} />
          </section>
        ))}
      </CardContent>
    </Card>
  );
}

/** Der Profillauf eines Versuchs, mit Grenzen und Überschreitungen. */
export function ProfillaufKarte({
  lauf,
  jetzt,
}: {
  lauf: Lauf;
  /** Wann die Angaben gelesen wurden: «vor 5 s» zählt von da an. */
  jetzt: Date;
}) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <CardTitle as="h2">Profillauf</CardTitle>
          <Zustand lauf={lauf} />
        </div>
        <CardDescription>
          Takt {lauf.takt_s ? dauer(lauf.takt_s * 1000) : "–"} je Lastzyklus, erster Start{" "}
          {zeit(lauf.erster_start)}, letzter {zeit(lauf.letzter_start)}. Die Regelgüte jedes Lastzyklus muss
          die Grenzen unten halten: R² mindestens, grösste Abweichung höchstens, als Anteil der
          Soll-Amplitude.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        <Fortschritt lauf={lauf} jetzt={jetzt} />
        <GrenzenPflege versuchId={lauf.versuch_id} grenzen={lauf.grenzen} />
        {lauf.ueberschreitungen ? (
          <div>
            <h3 className="mb-2 font-semibold">
              {lauf.ueberschreitungen === 1 ? "1 Lastzyklus" : `${ganz(lauf.ueberschreitungen)} Lastzyklen`} ausserhalb
              der Grenzen
              {lauf.ueberschreitungen > lauf.juengste_ueberschreitungen.length ? ", die jüngsten" : ""}
            </h3>
            <Table density="compact" aria-label="Lastzyklen ausserhalb der Grenzen">
              <TableHead>
                <TableRow>
                  <TableHeaderCell numeric>Lastzyklus</TableHeaderCell>
                  <TableHeaderCell>Was die Grenze verletzt</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {lauf.juengste_ueberschreitungen.map((u) => (
                  <TableRow key={`${u.datei_id}/${u.regelkreis}`}>
                    <TableCell numeric>
                      <Verweis zu={`/dateien/${u.datei_id}`}>{ganz(u.lastzyklus)}</Verweis>
                    </TableCell>
                    <TableCell>{u.text}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <p className="text-sm text-muted">Alle Lastzyklen halten die Grenzen der Regelgüte.</p>
        )}
      </CardContent>
    </Card>
  );
}
