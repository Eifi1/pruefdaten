// Die Folie zum Ablauf einer Änderung: neue Rechnung, falsche Rechnung, übrige Anwendung.
import { useState } from "react";

import { Verweis } from "../teile/Verweis";
import { Auswirkung } from "../teile/Auswirkung";
import { AENDERUNG, auswahlZu, FAELLE, FEHLER } from "./aendern";
import { Satz, Schrittwahl, Tabelle } from "./Bausteine";
import { BEISPIELE, guete, sollIst } from "./regelkreise";
import { Schaubild } from "./Schaubild";

/** Ein Fehler mit Zahlen, gerechnet wie in der Fachlogik: Beim RMSE fehlt die Wurzel. */
function Fehlerbeispiel() {
  const druck = BEISPIELE.find((b) => b.name === "Druck") ?? BEISPIELE[0];
  const { soll, ist } = sollIst(druck, 0);
  const g = guete(soll, ist);
  const zahl = (w: number) => w.toFixed(2);
  return (
    <div className="flex flex-col gap-2">
      <Tabelle
        name="Ein erfundener Fehler"
        kopf={["Regelgüte Druck", "alte Version, ohne Wurzel", "neue Version", ""]}
        zeilen={[
          ["Mittlere Abweichung", `${zahl(g.mae)} bar`, `${zahl(g.mae)} bar`, "gleich"],
          ["RMSE", `${zahl(g.rmse ** 2)} bar`, <strong key="neu">{zahl(g.rmse)} bar</strong>, "berichtigt"],
          ["Grösste Abweichung", `${zahl(g.groesste)} bar`, `${zahl(g.groesste)} bar`, "gleich"],
        ]}
      />
      <p className="text-sm text-muted">
        Erfundenes Beispiel: Diesen Fehler gab es in keiner Version. So sieht aus, was «Vergleichen mit» an einer Messdatei
        zeigt, sobald sie mit beiden Versionen gerechnet ist.
      </p>
    </div>
  );
}

export function Aendern() {
  const [n, setN] = useState(0);
  const fall = FAELLE[n];
  return (
    <>
      <Satz>
        Formeln stehen im Code und nicht in der Oberfläche. So geht jede Änderung durch dieselben Prüfungen, und zu
        jedem Kennwert lässt sich nachlesen, wie er gerechnet wurde.
      </Satz>
      <Schrittwahl titel={FAELLE.map((f) => f.name)} n={n} waehle={setN} />
      <p className="text-lg" aria-live="polite">
        {fall.text}
      </p>
      <Schaubild graph={AENDERUNG} name={`Der Weg einer Änderung: ${fall.name}`} auswahl={auswahlZu(fall)} />
      <Tabelle name={`Schritte: ${fall.name}`} kopf={["Schritt", "Was geschieht"]} zeilen={fall.schritte} />
      {fall.rechnung ? (
        <section className="flex flex-col gap-3 rounded-surface border border-subtle bg-surface p-4">
          <h2 className="font-semibold">Am Bestand dieser Anlage durchspielen</h2>
          <Auswirkung key={fall.rechnung} beginn={fall.rechnung} />
        </section>
      ) : null}
      {fall.rechnung === FEHLER ? <Fehlerbeispiel /> : null}
      <p className="text-muted">
        Was die installierte Version anders rechnet und wie viele Dateien das betrifft, steht vor der Freigabe unter{" "}
        <Verweis zu="/rechenvorschriften">Rechenvorschriften</Verweis>. Regeln zum Erkennen neuer Messprogramme brauchen
        diesen Weg nicht, sie werden in der Anwendung gepflegt: <Verweis zu="/regeln">Regeln</Verweis>.
      </p>
    </>
  );
}
