import {
  AlertBanner,
  Button,
  CopyableValue,
  DescriptionItem,
  DescriptionList,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  Tabs,
} from "@eifi1/ui-kit";
import { Download } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";

import { useAbfrage } from "../api/abfragen";
import { ladeHerunter, type Schemas } from "../api/client";
import { lesen } from "../api/wege";
import { ganz, zeit } from "../format";
import { Anstoss } from "../teile/Anstoss";
import { ReiterFassungen } from "../teile/datei/Fassungen";
import { ReiterKennwerte } from "../teile/datei/Kennwerte";
import { ReiterKollektiv } from "../teile/datei/Kollektiv";
import { ReiterZeitreihe } from "../teile/datei/Zeitreihe";
import { original } from "../teile/datei/original";
import { Geladen } from "../teile/Geladen";
import { Seite } from "../teile/Seite";
import { Status } from "../teile/Status";
import { Verweis } from "../teile/Verweis";
import { WegDerDatei } from "../teile/Weg";
import { Zurueckholen } from "../teile/Zurueckholen";

type Detail = Schemas["Dateidetail"];

type Reiter = "kennwerte" | "zeitreihe" | "kollektiv" | "fassungen";

function Stammdaten({ d }: { d: Detail }) {
  return (
    <Card>
      <CardContent className="pt-6">
        <DescriptionList layout="cards" columns={4}>
          <DescriptionItem term="Schlüssel im Speicher" span="full">
            <CopyableValue value={d.schluessel} size="sm" mono={false} name="Schlüssel" />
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
        <AlertBanner tone="danger" action={<Zurueckholen d={d} />}>
          Die Messdatei fehlt im Speicher seit {zeit(d.geloescht_am)}. Die Buchführung hält fest, dass es sie
          gab.
          {d.zurueckholbar
            ? " Ihre Fassungen liegen noch unter einem Löschvermerk, sie lässt sich zurückholen."
            : " Ihre Fassungen sind auch weg: Nur der Spiegel am zweiten Ort hat sie noch."}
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

export function Datei() {
  const pfad = { datei_id: Number(useParams().dateiId) };
  const [reiter, setReiter] = useState<Reiter>("kennwerte");
  const datei = useAbfrage(lesen("/api/dateien/{datei_id}", { pfad }), { alleSekunden: 10 });
  // Dieselbe Abfrage wie im Reiter Kennwerte: Der Weg nennt daraus Signale und Schwingspiele
  const gerechnet = datei.data?.fassungen_liste.some((f) => f.versionen.length > 0) ?? false;
  const kennwerte = useAbfrage(gerechnet ? lesen("/api/dateien/{datei_id}/kennwerte", { pfad }) : null);

  return (
    <Geladen abfrage={datei}>
      {(d) => {
        return (
          <Seite
            titel={d.name}
            beschreibung={<Status status={d.status} fehler={d.fehler} geloescht={d.geloescht} />}
            aktionen={
              <Button
                variant="secondary"
                disabled={d.geloescht}
                onClick={() => void ladeHerunter(original(d.id), d.name)}
              >
                <Download className="size-4" aria-hidden="true" />
                Originaldatei
              </Button>
            }
          >
            <Meldungen d={d} />
            <WegDerDatei d={d} kennwerte={kennwerte.data} />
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

