// Reiter «Kennwerte»: was gerechnet ist, woher es kommt, und zwei Rechnungen im Vergleich.
import {
  AlertBanner,
  Chip,
  DescriptionItem,
  DescriptionList,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";
import { useState } from "react";

import { useAbfrage } from "../../api/abfragen";
import type { Schemas } from "../../api/client";
import { lesen } from "../../api/wege";
import { ganz, kurzePruefsumme, zahl, zeit } from "../../format";
import { Geladen } from "../Geladen";
import { rechnung, vergleiche, type Kennwerte } from "../kennwerte";
import { KENNWERTE_IM_QUELLTEXT, zurStelle } from "../stelle";
import { Verweis } from "../Verweis";

type Detail = Schemas["Dateidetail"];

function Herkunft({ k }: { k: Kennwerte }) {
  const h = k.herkunft;
  return (
    <AlertBanner tone={h.sichtbar ? "success" : "warning"} variant="inline">
      {h.sichtbar
        ? "Das sind die Werte, die das Labor sieht. "
        : h.freigegeben_am
          ? "Nicht die gültigen Werte: Es gibt eine neuere Fassung oder eine neuere freigegebene Version. "
          : "Nicht freigegeben: Diese Werte sieht das Labor noch nicht. "}
      Gerechnet am {zeit(h.berechnet_am)} aus Fassung {h.fassung} (SHA-256 {kurzePruefsumme(h.sha256)}) mit
      Rechenvorschrift {h.version}
      {h.freigegeben_am ? `, freigegeben am ${zeit(h.freigegeben_am)}` : ""}.
    </AlertBanner>
  );
}

/** Verweise in den Quelltext der Version, mit der diese Werte gerechnet sind. */
function SoWirdGerechnet({ version }: { version: string }) {
  return (
    <nav aria-label="So wird gerechnet" className="text-sm">
      <span className="text-muted">So rechnet Version {version}: </span>
      {KENNWERTE_IM_QUELLTEXT.map(([kennwert, wort], i) => (
        <span key={kennwert}>
          {i > 0 ? <span className="text-muted"> · </span> : null}
          <Verweis zu={zurStelle(version, kennwert)}>{wort}</Verweis>
        </span>
      ))}
    </nav>
  );
}

function Kennwerttabelle({ k }: { k: Kennwerte }) {
  return (
    <div className="flex flex-col gap-6">
      <DescriptionList layout="cards" columns={5} numeric>
        <DescriptionItem term="Dauer">{zahl(k.datei.dauer_s)} s</DescriptionItem>
        <DescriptionItem term="Abtastrate">{zahl(k.datei.abtastrate_hz)} Hz</DescriptionItem>
        <DescriptionItem term="Schwingspiele">{ganz(k.datei.anzahl_schwingspiele)}</DescriptionItem>
        <DescriptionItem term="Steifigkeit">
          {k.datei.steifigkeit_n_je_mm === null ? "–" : `${zahl(k.datei.steifigkeit_n_je_mm, 5)} N/mm`}
        </DescriptionItem>
        <DescriptionItem term="Arbeit" hint="Aus Kraft und Geschwindigkeit. Leer ohne Geschwindigkeit.">
          {k.datei.arbeit_j === null ? "–" : `${zahl(k.datei.arbeit_j)} J`}
        </DescriptionItem>
      </DescriptionList>
      <Table density="compact" aria-label="Kennwerte je Kanal">
        <TableHead>
          <TableRow>
            <TableHeaderCell>Signal</TableHeaderCell>
            <TableHeaderCell>Messgrösse</TableHeaderCell>
            <TableHeaderCell numeric>Minimum</TableHeaderCell>
            <TableHeaderCell numeric>Maximum</TableHeaderCell>
            <TableHeaderCell numeric>Mittelwert</TableHeaderCell>
            <TableHeaderCell>Einheit</TableHeaderCell>
            <TableHeaderCell numeric>Werte</TableHeaderCell>
            <TableHeaderCell>Weitere</TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {k.kanaele.map((kanal) => (
            <TableRow key={kanal.signal}>
              <TableCell>
                {kanal.signal}{" "}
                {kanal.art === "berechnet" ? (
                  <Chip size="xs" tone="neutral" variant="outline">
                    berechnet
                  </Chip>
                ) : null}
              </TableCell>
              <TableCell>{kanal.messgroesse}</TableCell>
              <TableCell numeric>{zahl(kanal.minimum, 5)}</TableCell>
              <TableCell numeric>{zahl(kanal.maximum, 5)}</TableCell>
              <TableCell numeric>{zahl(kanal.mittelwert, 5)}</TableCell>
              <TableCell>{kanal.einheit}</TableCell>
              <TableCell numeric>{ganz(kanal.anzahl_werte)}</TableCell>
              <TableCell>
                {Object.entries(kanal.zusatz)
                  .map(([name, z]) => `${name} ${zahl(z.wert, 5)} ${z.einheit}`)
                  .join(", ")}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {k.regelguete.length > 0 ? (
        <Table density="compact" aria-label="Regelgüte">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Regelkreis</TableHeaderCell>
              <TableHeaderCell numeric>Mittlere Abweichung</TableHeaderCell>
              <TableHeaderCell numeric>RMSE</TableHeaderCell>
              <TableHeaderCell numeric>Grösste Abweichung</TableHeaderCell>
              <TableHeaderCell>Einheit</TableHeaderCell>
              <TableHeaderCell numeric>R²</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {k.regelguete.map((r) => (
              <TableRow key={r.regelkreis}>
                <TableCell>{r.regelkreis}</TableCell>
                <TableCell numeric>{zahl(r.mae, 5)}</TableCell>
                <TableCell numeric>{zahl(r.rmse, 5)}</TableCell>
                <TableCell numeric>{zahl(r.groesste_abweichung, 5)}</TableCell>
                <TableCell>{r.einheit}</TableCell>
                <TableCell numeric>{zahl(r.r2, 6)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}

function Vergleich({ a, b }: { a: Kennwerte; b: Kennwerte }) {
  const zeilen = vergleiche(a, b);
  const verschieden = zeilen.filter((z) => z.differenz !== 0).length;
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted">
        {verschieden === 0
          ? "Beide Rechnungen ergeben dieselben Kennwerte."
          : `${verschieden} von ${zeilen.length} Kennwerten unterscheiden sich.`}
      </p>
      <Table density="compact" aria-label="Vergleich zweier Rechnungen">
        <TableHead>
          <TableRow>
            <TableHeaderCell>Kennwert</TableHeaderCell>
            <TableHeaderCell numeric>{rechnung(a.herkunft.fassung, a.herkunft.version)}</TableHeaderCell>
            <TableHeaderCell numeric>{rechnung(b.herkunft.fassung, b.herkunft.version)}</TableHeaderCell>
            <TableHeaderCell numeric>Differenz</TableHeaderCell>
            <TableHeaderCell>Einheit</TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {zeilen.map((z) => (
            <TableRow key={z.schluessel} className={z.differenz === 0 ? "text-muted" : undefined}>
              <TableCell>
                {z.gruppe}: {z.bezeichnung}
              </TableCell>
              <TableCell numeric>{zahl(z.wert, 6)}</TableCell>
              <TableCell numeric>{zahl(z.anderer, 6)}</TableCell>
              <TableCell numeric>{z.differenz === null ? "–" : zahl(z.differenz, 3)}</TableCell>
              <TableCell>{z.einheit}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

export function ReiterKennwerte({ d }: { d: Detail }) {
  // Leer heisst: was das Labor sieht. Sonst «Fassung|Version».
  const [wahl, setWahl] = useState("");
  const [gegen, setGegen] = useState("");
  const kennwerte = (wert: string) => {
    const [fassung, version] = wert.split("|");
    const suche = wert ? { fassung: Number(fassung), version } : {};
    return lesen("/api/dateien/{datei_id}/kennwerte", { pfad: { datei_id: d.id }, suche });
  };
  const gewaehlt = useAbfrage(kennwerte(wahl));
  const anderer = useAbfrage(gegen ? kennwerte(gegen) : null);

  return (
    <Geladen abfrage={gewaehlt}>
      {(k) => (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:max-w-2xl">
            <Select label="Rechnung" value={wahl} onChange={(e) => setWahl(e.target.value)}>
              <option value="">gültige Fassung, freigegebene Version</option>
              {k.gerechnet.map((g) => (
                <option key={`${g.fassung}|${g.version}`} value={`${g.fassung}|${g.version}`}>
                  {rechnung(g.fassung, g.version)}
                  {g.freigegeben ? "" : " (nicht freigegeben)"}
                </option>
              ))}
            </Select>
            <Select
              label="Vergleichen mit"
              value={gegen}
              onChange={(e) => setGegen(e.target.value)}
              hint={k.gerechnet.length < 2 ? "Zu dieser Datei gibt es nur eine Rechnung." : undefined}
            >
              <option value="">kein Vergleich</option>
              {k.gerechnet
                .filter((g) => g.fassung !== k.herkunft.fassung || g.version !== k.herkunft.version)
                .map((g) => (
                  <option key={`${g.fassung}|${g.version}`} value={`${g.fassung}|${g.version}`}>
                    {rechnung(g.fassung, g.version)}
                    {g.freigegeben ? "" : " (nicht freigegeben)"}
                  </option>
                ))}
            </Select>
          </div>
          <Herkunft k={k} />
          <SoWirdGerechnet version={k.herkunft.version} />
          {gegen && anderer.data ? <Vergleich a={k} b={anderer.data} /> : <Kennwerttabelle k={k} />}
        </div>
      )}
    </Geladen>
  );
}
