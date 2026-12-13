import {
  AlertBanner,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  StatTile,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@eifi1/ui-kit";

import { useAbfrage, useAusloesen, useRolle } from "../api/abfragen";
import type { Schemas } from "../api/client";
import { ganz, groesse, vor, zeit } from "../format";
import { Geladen } from "../teile/Geladen";
import { kontakt } from "../teile/kontakt";
import { Seite } from "../teile/Seite";
import { Verweis } from "../teile/Verweis";

type StandDaten = Schemas["Stand"];

function Kacheln({ s }: { s: StandDaten }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <StatTile label="Geprüft" value={ganz(s.dateien.geprueft ?? 0)} tone="success" />
      <StatTile
        label="Rückstau"
        value={ganz(s.rueckstau)}
        tone={s.rueckstau > 0 ? "info" : "neutral"}
        description="eingegangen, noch nicht ausgewertet"
      />
      <StatTile
        label="Quarantäne"
        value={ganz(s.dateien.quarantaene ?? 0)}
        tone={(s.dateien.quarantaene ?? 0) > 0 ? "warning" : "neutral"}
      />
      <StatTile
        label="Fehlgeschlagen"
        value={ganz(s.fehlgeschlagen.length)}
        tone={s.fehlgeschlagen.length > 0 ? "danger" : "neutral"}
        description="technischer Fehler beim Auswerten"
      />
      <StatTile
        label="Fehlt im Speicher"
        value={ganz(s.mit_loeschvermerk)}
        tone={s.mit_loeschvermerk > 0 ? "danger" : "neutral"}
      />
      <StatTile label="Belegter Speicher" value={groesse(s.belegt_byte)} description="alle Fassungen" />
    </div>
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
        <Table density="compact" aria-label="Letzter Kontakt je Messrechner">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Letzter Kontakt</TableHeaderCell>
              <TableHeaderCell numeric>Wartet auf Quittung</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody empty="Noch kein Messrechner hat sich gemeldet.">
            {s.messrechner.map((m) => (
              <TableRow key={m.pruefstand}>
                <TableCell>{m.pruefstand}</TableCell>
                <TableCell>
                  <StatusDot status={kontakt(m.letzter_kontakt, jetzt)} label={vor(m.letzter_kontakt, jetzt)} />
                  <span className="ms-2 text-muted">{m.letzter_kontakt ? zeit(m.letzter_kontakt) : ""}</span>
                </TableCell>
                <TableCell numeric>{ganz(m.wartet_auf_quittung)}</TableCell>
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
  const jetzt = useAusloesen<Schemas["AbgleichAus"]>(() => "/api/abgleiche");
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
            {ganz(lauf.fehlt_im_speicher)} fehlen im Speicher, {ganz(lauf.wieder_da)} wieder da.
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

function LiegenGeblieben({ s }: { s: StandDaten }) {
  if (s.liegen_geblieben.length === 0) return null;
  return (
    <Card tone="warning">
      <CardHeader>
        <CardTitle as="h2">Liegen gebliebene Messungen</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="mb-3 text-sm">
          Diese vorläufigen Dateien haben sich seit über einem Tag nicht geändert. Der Lauf ist vermutlich
          abgebrochen.
        </p>
        <Table density="compact" aria-label="Liegen gebliebene vorläufige Dateien">
          <TableHead>
            <TableRow>
              <TableHeaderCell>Prüfstand</TableHeaderCell>
              <TableHeaderCell>Datei</TableHeaderCell>
              <TableHeaderCell numeric>Grösse</TableHeaderCell>
              <TableHeaderCell>Letzte Änderung</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {s.liegen_geblieben.map((g) => (
              <TableRow key={`${g.pruefstand}/${g.datei}`}>
                <TableCell>{g.pruefstand}</TableCell>
                <TableCell>{g.datei}</TableCell>
                <TableCell numeric>{groesse(g.groesse_byte)}</TableCell>
                <TableCell>{zeit(g.letzte_aenderung)}</TableCell>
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
                  <Verweis zu={`/dateien/${f.datei_id}`}>{f.schluessel.split("/").pop()}</Verweis>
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
  const stand = useAbfrage<StandDaten>("/api/stand", undefined, { alleSekunden: 10 });
  return (
    <Seite titel="Stand" beschreibung="Was eingegangen ist, was wartet und wo jemand hinsehen muss.">
      <Geladen abfrage={stand}>
        {(s) => (
          <>
            <Hinweise s={s} />
            <Kacheln s={s} />
            <Fehlgeschlagen s={s} />
            <LiegenGeblieben s={s} />
            <div className="grid gap-4 lg:grid-cols-2">
              <Messrechner s={s} />
              <Abgleich s={s} />
            </div>
          </>
        )}
      </Geladen>
    </Seite>
  );
}
