import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  Chip,
  CopyButton,
  DescriptionItem,
  DescriptionList,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
  Tabs,
} from "@eifi1/ui-kit";
import { Check, Download, Minus } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import { adresse, ladeHerunter, type Schemas } from "../api/client";
import { ganz, groesse, kurzePruefsumme, zahl, zeit } from "../format";
import { Anstoss } from "../teile/Anstoss";
import { Geladen } from "../teile/Geladen";
import { rechnung, vergleiche, type Kennwerte } from "../teile/kennwerte";
import { KollektivMatrix } from "../teile/KollektivMatrix";
import { Seite } from "../teile/Seite";
import { Status } from "../teile/Status";
import { statusWort } from "../teile/statusWort";
import { Verweis } from "../teile/Verweis";
import type { Vorschau } from "../teile/vorschau";
import { Zeitreihe } from "../teile/Zeitreihe";

type Detail = Schemas["Dateidetail"];
type Reiter = "kennwerte" | "zeitreihe" | "kollektiv" | "fassungen";

function JaNein({ ja }: { ja: boolean }) {
  return ja ? (
    <Check className="inline size-4 text-success" aria-label="ja" />
  ) : (
    <Minus className="inline size-4 text-muted" aria-label="nein" />
  );
}

function Stammdaten({ d }: { d: Detail }) {
  return (
    <Card>
      <CardContent className="pt-6">
        <DescriptionList layout="cards" columns={4}>
          <DescriptionItem term="Schlüssel im Speicher" span="full">
            <span className="break-all">{d.schluessel}</span> <CopyButton text={d.schluessel} size="sm" />
          </DescriptionItem>
          <DescriptionItem term="Prüfstand">{d.pruefstand}</DescriptionItem>
          <DescriptionItem term="Messprogramm">{d.messprogramm ?? "–"}</DescriptionItem>
          <DescriptionItem term="Versuch">
            {d.versuch_id ? <Verweis zu={`/versuche/${d.versuch_id}`}>{d.versuch}</Verweis> : "nicht zugeordnet"}
          </DescriptionItem>
          <DescriptionItem term="Lastzyklus">{ganz(d.lastzyklus)}</DescriptionItem>
          <DescriptionItem term="Auftrag">{d.versuch_daten?.auftrag ?? "–"}</DescriptionItem>
          <DescriptionItem term="Projekt">{d.versuch_daten?.projekt ?? "–"}</DescriptionItem>
          <DescriptionItem term="Prüfling">{d.versuch_daten?.pruefling ?? "–"}</DescriptionItem>
          <DescriptionItem term="Start der Messung">{zeit(d.startzeit)}</DescriptionItem>
        </DescriptionList>
      </CardContent>
    </Card>
  );
}

function Meldungen({ d }: { d: Detail }) {
  return (
    <>
      {d.geloescht ? (
        <AlertBanner tone="danger">
          Die Messdatei fehlt im Speicher seit {zeit(d.geloescht_am)}. Die Buchführung hält fest, dass es sie
          gab.
        </AlertBanner>
      ) : null}
      {d.status === "quarantaene" ? (
        <AlertBanner tone="warning" action={<Anstoss dateiId={d.id} klein />}>
          In der Quarantäne: {d.quarantaene_grund}
        </AlertBanner>
      ) : null}
      {d.fehler ? (
        <AlertBanner tone="danger" action={<Anstoss dateiId={d.id} klein />}>
          Technischer Fehler beim Verarbeiten ({d.fehlversuche} Versuche, zuletzt {zeit(d.fehler_am)}):{" "}
          {d.fehler}
        </AlertBanner>
      ) : null}
    </>
  );
}

// --- Kennwerte ---------------------------------------------------------------------------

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
              <TableHeaderCell numeric>mittlere Abweichung</TableHeaderCell>
              <TableHeaderCell numeric>RMSE</TableHeaderCell>
              <TableHeaderCell numeric>grösste Abweichung</TableHeaderCell>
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

function ReiterKennwerte({ d }: { d: Detail }) {
  // Leer heisst: was das Labor sieht. Sonst «Fassung|Version».
  const [wahl, setWahl] = useState("");
  const [gegen, setGegen] = useState("");
  const angaben = (wert: string) => {
    const [fassung, version] = wert.split("|");
    return wert ? { fassung, version } : undefined;
  };
  const gewaehlt = useAbfrage<Kennwerte>(`/api/dateien/${d.id}/kennwerte`, angaben(wahl));
  const anderer = useAbfrage<Kennwerte>(gegen ? `/api/dateien/${d.id}/kennwerte` : null, angaben(gegen));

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
          {gegen && anderer.data ? <Vergleich a={k} b={anderer.data} /> : <Kennwerttabelle k={k} />}
        </div>
      )}
    </Geladen>
  );
}

// --- Zeitreihe ---------------------------------------------------------------------------

function ReiterZeitreihe({ d }: { d: Detail }) {
  const [kanal, setKanal] = useState("kraft_ist");
  const [dazu, setDazu] = useState("");
  const eigene = useAbfrage<Vorschau>(`/api/dateien/${d.id}/vorschau`);
  const nachbarn = useAbfrage<Schemas["Dateiliste"]>(
    d.versuch_id ? "/api/dateien" : null,
    { versuch_id: d.versuch_id, status: "geprueft", je_seite: 200 },
  );
  const andere = useAbfrage<Vorschau>(dazu ? `/api/dateien/${dazu}/vorschau` : null);
  const andererName = nachbarn.data?.zeilen.find((z) => String(z.id) === dazu);

  return (
    <Geladen abfrage={eigene}>
      {(vorschau) => (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:max-w-2xl">
            <Select label="Kanal" value={kanal} onChange={(e) => setKanal(e.target.value)}>
              {Object.entries(vorschau.kanaele).map(([signal, werte]) => (
                <option key={signal} value={signal}>
                  {signal} in {werte.einheit}
                </option>
              ))}
            </Select>
            <Select label="Darüberlegen" value={dazu} onChange={(e) => setDazu(e.target.value)}>
              <option value="">keinen anderen Lastzyklus</option>
              {(nachbarn.data?.zeilen ?? [])
                .filter((z) => z.id !== d.id)
                .sort((a, b) => (a.lastzyklus ?? 0) - (b.lastzyklus ?? 0))
                .map((z) => (
                  <option key={z.id} value={z.id}>
                    Lastzyklus {z.lastzyklus}
                  </option>
                ))}
            </Select>
          </div>
          <Zeitreihe
            kanal={kanal}
            vorschauen={dazu ? [vorschau, andere.data] : [vorschau]}
            namen={[`Lastzyklus ${d.lastzyklus ?? "?"}`, `Lastzyklus ${andererName?.lastzyklus ?? "?"}`]}
          />
          <p className="text-sm text-muted">
            Hüllkurve aus Minimum und Maximum je Abschnitt von {zahl(vorschau.abschnitt_s * 1000, 3)} ms.
            Jeder Messwert liegt zwischen den beiden Linien, Spitzen gehen nicht verloren. Für einzelne
            Messwerte gibt es die Originaldatei.
          </p>
        </div>
      )}
    </Geladen>
  );
}

// --- Kollektiv ---------------------------------------------------------------------------

function ReiterKollektiv({ d }: { d: Detail }) {
  const [signal, setSignal] = useState("kraft_ist");
  const kollektiv = useAbfrage<Schemas["KollektivAus"]>(`/api/dateien/${d.id}/kollektiv`, { signal });
  return (
    <div className="flex flex-col gap-4">
      <div className="max-w-xs">
        <Select label="Signal" value={signal} onChange={(e) => setSignal(e.target.value)}>
          <option value="kraft_ist">Kraft Ist</option>
          <option value="kraft_soll">Kraft Soll</option>
        </Select>
      </div>
      <Geladen abfrage={kollektiv}>{(daten) => <KollektivMatrix kollektiv={daten} />}</Geladen>
    </div>
  );
}

// --- Fassungen und Verlauf ---------------------------------------------------------------

function ReiterFassungen({ d }: { d: Detail }) {
  const lade = (nummer: number) =>
    void ladeHerunter(adresse(`/api/dateien/${d.id}/original`, { fassung: nummer }), d.name);
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h3 className="mb-2 font-semibold">Fassungen</h3>
        <Table density="compact" aria-label="Fassungen der Messdatei">
          <TableHead>
            <TableRow>
              <TableHeaderCell numeric>Fassung</TableHeaderCell>
              <TableHeaderCell>Eingegangen</TableHeaderCell>
              <TableHeaderCell numeric>Grösse</TableHeaderCell>
              <TableHeaderCell>SHA-256</TableHeaderCell>
              <TableHeaderCell align="center">Quittung</TableHeaderCell>
              <TableHeaderCell align="center">Vorschau</TableHeaderCell>
              <TableHeaderCell>Gerechnet mit</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {d.fassungen_liste.map((f) => (
              <TableRow key={f.nummer}>
                <TableCell numeric>
                  {f.nummer}{" "}
                  {f.gueltig ? (
                    <Chip size="xs" tone="success">
                      gültig
                    </Chip>
                  ) : null}
                </TableCell>
                <TableCell>{zeit(f.eingegangen_am)}</TableCell>
                <TableCell numeric>{groesse(f.groesse_byte)}</TableCell>
                <TableCell>
                  <code>{kurzePruefsumme(f.sha256)}</code> <CopyButton text={f.sha256} size="sm" />
                </TableCell>
                <TableCell align="center">
                  <JaNein ja={f.quittiert} />
                </TableCell>
                <TableCell align="center">
                  <JaNein ja={f.vorschau} />
                </TableCell>
                <TableCell>{f.versionen.join(", ") || "–"}</TableCell>
                <TableCell align="end">
                  <Button variant="ghost" size="sm" onClick={() => lade(f.nummer)}>
                    <Download className="size-4" aria-hidden="true" />
                    Original
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="mt-2 text-sm text-muted">
          Die Quittung erlaubt dem Messrechner, seine Kopie nach der Frist zu löschen. Eine Nachlieferung ist
          eine neue Fassung, die alte bleibt im Speicher.
        </p>
      </div>
      <div>
        <h3 className="mb-2 font-semibold">Verlauf</h3>
        <Table density="compact" aria-label="Ereignisse der Messdatei">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Zeit</TableHeaderCell>
              <TableHeaderCell>Status</TableHeaderCell>
              <TableHeaderCell>Grund</TableHeaderCell>
              <TableHeaderCell>Ausgelöst von</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {d.ereignisse.map((e, i) => (
              <TableRow key={i}>
                <TableCell>{zeit(e.zeit)}</TableCell>
                <TableCell>
                  {e.status_alt && e.status_alt !== e.status_neu ? `${statusWort(e.status_alt)} → ` : ""}
                  {statusWort(e.status_neu)}
                </TableCell>
                <TableCell>{e.grund}</TableCell>
                <TableCell>{e.wer}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

export function Datei() {
  const { dateiId = "" } = useParams();
  const [reiter, setReiter] = useState<Reiter>("kennwerte");
  const datei = useAbfrage<Detail>(`/api/dateien/${dateiId}`, undefined, { alleSekunden: 10 });

  return (
    <Geladen abfrage={datei}>
      {(d) => {
        const gerechnet = d.fassungen_liste.some((f) => f.versionen.length > 0);
        return (
          <Seite
            titel={d.name}
            beschreibung={<Status status={d.status} fehler={d.fehler} geloescht={d.geloescht} />}
            aktionen={
              <Button
                variant="secondary"
                disabled={d.geloescht}
                onClick={() => void ladeHerunter(`/api/dateien/${d.id}/original`, d.name)}
              >
                <Download className="size-4" aria-hidden="true" />
                Originaldatei
              </Button>
            }
          >
            <Meldungen d={d} />
            <Stammdaten d={d} />
            <Card>
              <CardHeader>
                <Tabs<Reiter>
                  aria-label="Ansichten der Messdatei"
                  active={reiter}
                  onChange={setReiter}
                  tabs={[
                    { id: "kennwerte", label: "Kennwerte", empty: !gerechnet },
                    { id: "zeitreihe", label: "Zeitreihe", empty: !gerechnet },
                    { id: "kollektiv", label: "Kollektiv", empty: !gerechnet },
                    { id: "fassungen", label: "Fassungen und Verlauf" },
                  ]}
                />
              </CardHeader>
              <CardContent>
                {reiter === "fassungen" ? (
                  <ReiterFassungen d={d} />
                ) : !gerechnet ? (
                  <CardDescription>
                    Zu dieser Datei gibt es noch keine Kennwerte. Der Grund steht oben oder im Verlauf.
                  </CardDescription>
                ) : reiter === "kennwerte" ? (
                  <ReiterKennwerte d={d} />
                ) : reiter === "zeitreihe" ? (
                  <ReiterZeitreihe d={d} />
                ) : (
                  <ReiterKollektiv d={d} />
                )}
              </CardContent>
            </Card>
          </Seite>
        );
      }}
    </Geladen>
  );
}

