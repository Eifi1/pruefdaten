import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Select,
  SeriesChart,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { useChartHex } from "../erscheinung";
import { ganz, zahl, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { KollektivAnsicht } from "../teile/KollektivAnsicht";
import { ProfillaufKarte } from "../teile/Profillauf";
import { PruefberichteKarte } from "../teile/Pruefberichte";
import { Aenderungen, StammdatenKarte } from "../teile/VersuchPflege";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type VerlaufDaten = Schemas["Verlauf"];
const ZUERST = "datei.steifigkeit_n_je_mm";

function Verlauf({ verlauf }: { verlauf: VerlaufDaten }) {
  const [schluessel, setSchluessel] = useState(ZUERST);
  const farben = useChartHex();
  const zuDatei = useNavigate();
  const groesse = verlauf.groessen.find((g) => g.schluessel === schluessel) ?? verlauf.groessen[0];
  if (!groesse || verlauf.punkte.length === 0) {
    return (
      <EmptyState
        variant="inline"
        title="Noch keine Kennwerte"
        hint="Das Labor sieht Kennwerte erst, wenn die Rechenvorschrift freigegeben ist."
      />
    );
  }
  const gruppen = [...new Set(verlauf.groessen.map((g) => g.gruppe))];
  const zeilen = verlauf.punkte.map((p) => ({
    lastzyklus: p.lastzyklus ?? 0,
    wert: p.werte[groesse.schluessel] ?? null,
    datei_id: p.datei_id,
  }));
  return (
    <div className="flex flex-col gap-4">
      <div className="max-w-sm">
        <Select label="Kennwert" groupInValue value={groesse.schluessel} onChange={(e) => setSchluessel(e.target.value)}>
          {gruppen.map((gruppe) => (
            <optgroup key={gruppe} label={gruppe}>
              {verlauf.groessen
                .filter((g) => g.gruppe === gruppe)
                .map((g) => (
                  <option key={g.schluessel} value={g.schluessel}>
                    {g.bezeichnung}
                    {g.einheit ? ` in ${g.einheit}` : ""}
                  </option>
                ))}
            </optgroup>
          ))}
        </Select>
      </div>
      <SeriesChart
        aria-label={`${groesse.gruppe}: ${groesse.bezeichnung} über die Lastzyklen`}
        rows={zeilen}
        series={[{ key: "wert", label: `${groesse.gruppe}: ${groesse.bezeichnung}`, color: farben[0], dot: true, axis: "y", curve: "linear" }]}
        x={{ type: "number", key: "lastzyklus", title: "Lastzyklus", integerTicks: true }}
        axes={[
          {
            id: "y",
            title: groesse.einheit ? `${groesse.bezeichnung} in ${groesse.einheit}` : groesse.bezeichnung,
            format: (wert) => zahl(wert, 4),
          },
        ]}
        valueFormat={(wert) => `${zahl(wert, 5)} ${groesse.einheit}`}
        height={320}
        animationMs={0}
        onPointClick={(treffer) => zuDatei(`/dateien/${treffer.row.datei_id}`)}
      />
      <Table density="compact" hover aria-label="Kennwert je Lastzyklus">
        <TableHead>
          <TableRow>
            <TableHeaderCell numeric>Lastzyklus</TableHeaderCell>
            <TableHeaderCell>Start der Messung</TableHeaderCell>
            <TableHeaderCell numeric>
              {groesse.bezeichnung}
              {groesse.einheit ? ` in ${groesse.einheit}` : ""}
            </TableHeaderCell>
            <TableHeaderCell numeric>Fassung</TableHeaderCell>
            <TableHeaderCell>Rechenvorschrift</TableHeaderCell>
            <TableHeaderCell />
          </TableRow>
        </TableHead>
        <TableBody>
          {verlauf.punkte.map((p) => (
            <TableRow key={p.datei_id}>
              <TableCell numeric>{ganz(p.lastzyklus)}</TableCell>
              <TableCell>{zeit(p.startzeit)}</TableCell>
              <TableCell numeric>{zahl(p.werte[groesse.schluessel], 6)}</TableCell>
              <TableCell numeric>{p.fassung}</TableCell>
              <TableCell>{p.version}</TableCell>
              <TableCell align="end">
                <Verweis zu={`/dateien/${p.datei_id}`}>zur Datei</Verweis>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** Die Signale, zu denen der Verlauf Kennwerte hat: «kraft_ist.maximum» gehört zu kraft_ist. */
function gemessene(verlauf: VerlaufDaten): string[] {
  return [...new Set(verlauf.groessen.map((g) => g.schluessel.split(".")[0]))];
}

export function Versuch() {
  const versuchId = Number(useParams().versuchId);
  const verlauf = useAbfrage(lesen("/api/versuche/{versuch_id}/verlauf", { pfad: { versuch_id: versuchId } }), { alleSekunden: 30 });
  const profile = useAbfrage(lesen("/api/profillaeufe", { suche: { versuch_id: versuchId } }), { alleSekunden: 30 });
  const lauf = profile.data?.laeufe.find((l) => l.versuch_id === versuchId);
  return (
    <Geladen abfrage={verlauf}>
      {(daten) => {
        const v = daten.versuch;
        return (
          <Seite
            titel={v.name}
            beschreibung={`Dauerlauf auf Prüfstand ${v.pruefstand}`}
            aktionen={
              <Button href={`/dateien?versuch_id=${v.id}`} variant="secondary">
                Dateien dieses Versuchs
              </Button>
            }
          >
            {v.quarantaene > 0 ? (
              <AlertBanner tone="warning">
                {ganz(v.quarantaene)} Dateien dieses Versuchs stehen in der Quarantäne und fehlen im Verlauf.
              </AlertBanner>
            ) : null}
            <StammdatenKarte key={`${v.auftrag}/${v.projekt}/${v.pruefling}/${v.lastzyklen_geplant}`} v={v} />
            {lauf ? <ProfillaufKarte lauf={lauf} jetzt={new Date(profile.dataUpdatedAt)} /> : null}
            <PruefberichteKarte reihe={{ art: "versuche", id: v.id, name: v.name }} />
            <Card>
              <CardHeader>
                <CardTitle as="h2">Verlauf über den Dauerlauf</CardTitle>
                <CardDescription>
                  Je Lastzyklus die gültige Fassung in der zuletzt freigegebenen Rechenvorschrift. Ein
                  Punkt führt zur Messdatei.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Verlauf verlauf={daten} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle as="h2">Kollektiv des Dauerlaufs</CardTitle>
                <CardDescription>Die Kollektive aller Lastzyklen zusammengezählt.</CardDescription>
              </CardHeader>
              <CardContent>
                <KollektivAnsicht
                  kollektivZu={(signal) =>
                    lesen("/api/versuche/{versuch_id}/kollektiv", { pfad: { versuch_id: v.id }, suche: { signal } })
                  }
                  gemessen={gemessene(daten)}
                />
              </CardContent>
            </Card>
            <Aenderungen versuchId={v.id} />
          </Seite>
        );
      }}
    </Geladen>
  );
}
