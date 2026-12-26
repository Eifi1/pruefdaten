import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Chip,
  ProcessSteps,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAbfrage, useAusloesen, useIch, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { anfrage, lesen } from "../api/wege";
import { dateiname, ganz, groesse, vor, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { kontakt } from "../teile/kontakt";
import { LiegenGeblieben } from "../teile/LiegenGeblieben";
import { LaufendeProfile } from "../teile/Profillauf";
import { Seite } from "../teile/Seite";
import { stationen } from "../teile/stationen";
import { Verweis } from "../teile/Verweis";

type StandDaten = Schemas["Stand"];

function WegDerDateien({ s }: { s: StandDaten }) {
  const steps = stationen(s).map((st) => ({
    key: st.key,
    label: st.label,
    state: st.state,
    time: st.time,
    detail: (
      <>
        {st.hinweise.map((h, i) => (
          <span key={i} className="block">
            {h.verweis ? <Verweis zu={h.verweis}>{h.text}</Verweis> : h.text}
          </span>
        ))}
      </>
    ),
  }));
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Weg der Messdateien</CardTitle>
        <CardDescription>
          Wie viele Dateien an jeder Station angekommen sind. Ein Verweis zeigt die betroffenen in der Liste.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ProcessSteps aria-label="Weg der Messdateien" steps={steps} />
      </CardContent>
    </Card>
  );
}

function Messrechner({ s }: { s: StandDaten }) {
  const jetzt = new Date(s.zeit);
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Messrechner</CardTitle>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Stand der Messrechner">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Letzter Kontakt</TableHeaderCell>
              <TableHeaderCell numeric>Geht nicht hoch</TableHeaderCell>
              <TableHeaderCell numeric>Auf dem Messrechner</TableHeaderCell>
              <TableHeaderCell numeric>Wartet auf Quittung</TableHeaderCell>
              <TableHeaderCell numeric>Lokal gelöscht</TableHeaderCell>
              <TableHeaderCell numeric>Freier Platz</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody empty="Noch kein Messrechner hat sich gemeldet.">
            {s.messrechner.map((m) => (
              <TableRow key={m.pruefstand}>
                <TableCell>{m.pruefstand}</TableCell>
                <TableCell>
                  <StatusDot status={kontakt(m.letzter_kontakt, jetzt)} label={vor(m.letzter_kontakt, jetzt)} />
                  <span className="ms-2 text-muted">{m.letzter_kontakt ? zeit(m.letzter_kontakt) : ""}</span>
                  {m.unlesbar ? (
                    <Chip size="xs" tone="danger" className="ms-2">
                      Lebenszeichen nicht lesbar
                    </Chip>
                  ) : null}
                </TableCell>
                <TableCell numeric>{ganz(m.wartet_auf_hochladen)}</TableCell>
                <TableCell numeric>{ganz(m.lokal_vorhanden)}</TableCell>
                <TableCell numeric>{ganz(m.wartet_auf_quittung)}</TableCell>
                <TableCell numeric>{ganz(m.lokal_geloescht)}</TableCell>
                <TableCell numeric>{m.freier_platz_byte === null ? "–" : groesse(m.freier_platz_byte)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function Abgleich({ s }: { s: StandDaten }) {
  const rolle = useRolle("verwaltung");
  const jetzt = useAusloesen(() => anfrage("post", "/api/abgleiche"));
  const lauf = s.letzter_abgleich;
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Abgleich von Speicher und Buchführung</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {lauf ? (
          <p className="text-sm">
            Zuletzt {vor(lauf.zeit, new Date(s.zeit))} durch {lauf.wer} ({zeit(lauf.zeit)}):{" "}
            {ganz(lauf.nachverbucht)} nachverbucht, {ganz(lauf.nachquittiert)} nachquittiert,{" "}
            {ganz(lauf.fehlt_im_speicher)} fehlen im Speicher, {ganz(lauf.wieder_da)} wieder da
            {lauf.schluessel.berichte?.length
              ? `, ${ganz(lauf.schluessel.berichte.length)} Berichte der Messrechner nachgeholt`
              : ""}
            {lauf.alte_lebenszeichen > 0
              ? `, ${ganz(lauf.alte_lebenszeichen)} alte Lebenszeichen gelöscht (älter als eine Stunde)`
              : ""}
            .
          </p>
        ) : (
          <p className="text-sm text-muted">Noch kein Abgleich gelaufen.</p>
        )}
        {lauf && lauf.fehlt_im_speicher > 0 ? (
          <AlertBanner tone="danger">
            Im Speicher fehlen: {(lauf.schluessel.fehlt_im_speicher ?? []).join(", ")}
          </AlertBanner>
        ) : null}
        {jetzt.error ? <AlertBanner tone="danger">{jetzt.error.message}</AlertBanner> : null}
        <div>
          <Button
            variant="secondary"
            size="sm"
            pending={jetzt.isPending}
            disabled={!rolle.darf}
            disabledReason={rolle.grund}
            onClick={() => jetzt.mutate()}
          >
            Jetzt abgleichen
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function Hinweise({ s }: { s: StandDaten }) {
  return (
    <>
      {!s.version_freigegeben ? (
        <AlertBanner
          tone="warning"
          action={
            <Button href="/rechenvorschriften" variant="secondary" size="sm">
              Zur Freigabe
            </Button>
          }
        >
          Die installierte Rechenvorschrift {s.installierte_version} ist nicht freigegeben. Das Labor sieht
          ihre Kennwerte noch nicht.
        </AlertBanner>
      ) : null}
      {s.nicht_nachgerechnet > 0 ? (
        <AlertBanner tone="info">
          {ganz(s.nicht_nachgerechnet)} geprüfte Dateien sind noch nicht mit Version {s.installierte_version}{" "}
          nachgerechnet.
        </AlertBanner>
      ) : null}
    </>
  );
}

const ROLLE: Record<string, string> = {
  pruefen: "Prüfen",
  fachverantwortung: "Fachverantwortung",
  verwaltung: "Verwaltung",
};

/** Was zu klären ist, mit der Rolle, an die es geht. Die eigenen Meldungen stehen oben. */
function Meldungen({ s }: { s: StandDaten }) {
  const ich = useIch();
  const meine = new Set(ich.data?.rollen ?? []);
  if (s.meldungen.length === 0) {
    return (
      <AlertBanner tone="success" variant="inline">
        Keine offenen Meldungen.
      </AlertBanner>
    );
  }
  const sortiert = [...s.meldungen].sort((a, b) => Number(meine.has(b.zustaendig)) - Number(meine.has(a.zustaendig)));
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Meldungen</CardTitle>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Offene Meldungen">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Zuständig</TableHeaderCell>
              <TableHeaderCell>Meldung</TableHeaderCell>
              <TableHeaderCell>Seit</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {sortiert.map((m, i) => (
              <TableRow key={i}>
                <TableCell>
                  <Chip size="sm" tone={meine.has(m.zustaendig) ? "warning" : "neutral"}>
                    {ROLLE[m.zustaendig] ?? m.zustaendig}
                  </Chip>
                </TableCell>
                <TableCell>{m.text}</TableCell>
                <TableCell>{m.seit ? zeit(m.seit) : "–"}</TableCell>
                <TableCell align="end">{m.verweis === "/" ? null : <Verweis zu={m.verweis}>ansehen</Verweis>}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}


function NichtHochgeladen({ s }: { s: StandDaten }) {
  const wartend = s.messrechner.flatMap((m) => m.wartend.map((w) => ({ ...w, pruefstand: m.pruefstand })));
  if (wartend.length === 0) return null;
  return (
    <Card tone="warning">
      <CardHeader>
        <CardTitle as="h2">Fertige Dateien, die nicht hochgehen</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="mb-3 text-sm">
          Der Übergabedienst versucht es bei jedem Durchlauf wieder. Der Grund steht dabei, die ältesten
          zuerst.
        </p>
        <Table density="compact" aria-label="Fertige Dateien, die nicht hochgehen">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell numeric>Grösse</TableHeaderCell>
              <TableHeaderCell>Fertig seit</TableHeaderCell>
              <TableHeaderCell>Grund</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {wartend.map((w) => (
              <TableRow key={`${w.pruefstand}/${w.datei}`}>
                <TableCell>{w.pruefstand}</TableCell>
                <TableCell>{w.datei}</TableCell>
                <TableCell numeric>{groesse(w.groesse_byte)}</TableCell>
                <TableCell>{zeit(w.fertig_seit)}</TableCell>
                <TableCell>{w.fehler}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function Fehlgeschlagen({ s }: { s: StandDaten }) {
  if (s.fehlgeschlagen.length === 0) return null;
  return (
    <Card tone="danger">
      <CardHeader>
        <CardTitle as="h2">Fehlgeschlagene Läufe</CardTitle>
      </CardHeader>
      <CardContent>
        <Table density="compact" aria-label="Dateien mit technischem Fehler">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell>Fehler</TableHeaderCell>
              <TableHeaderCell numeric>Versuche</TableHeaderCell>
              <TableHeaderCell>Zuletzt</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {s.fehlgeschlagen.map((f) => (
              <TableRow key={f.datei_id}>
                <TableCell>
                  <Verweis zu={`/dateien/${f.datei_id}`}>{dateiname(f.schluessel)}</Verweis>
                </TableCell>
                <TableCell>{f.fehler}</TableCell>
                <TableCell numeric>{f.fehlversuche}</TableCell>
                <TableCell>{zeit(f.fehler_am)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function Stand() {
  const stand = useAbfrage(lesen("/api/stand"), { alleSekunden: 10 });
  return (
    <Seite titel="Stand" beschreibung="Was eingegangen ist, was wartet und wo jemand hinsehen muss.">
      <Geladen abfrage={stand}>
        {(s) => (
          <>
            <Hinweise s={s} />
            <WegDerDateien s={s} />
            <LaufendeProfile laeufe={s.profillaeufe} zeit={s.zeit} />
            <Meldungen s={s} />
            <NichtHochgeladen s={s} />
            <LiegenGeblieben s={s} />
            <Fehlgeschlagen s={s} />
            <Messrechner s={s} />
            <Abgleich s={s} />
          </>
        )}
      </Geladen>
    </Seite>
  );
}
