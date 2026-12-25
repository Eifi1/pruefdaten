// Folie zur Regelgüte: Soll und Ist für jede geregelte Messgrösse, gut und schlecht geregelt.
import { Button } from "@eifi1/ui-kit";
import { useState } from "react";

import { zahl } from "../format";
import { Verweis } from "../teile/Verweis";
import { Kachel, Satz, Schrittwahl, Tabelle } from "./Bausteine";
import { type Beispiel, BEISPIELE, GRENZE, guete, sollIst } from "./regelkreise";

const B = 760;
const H = 260;

function Verlauf({ b, soll, ist }: { b: Beispiel; soll: number[]; ist: number[] }) {
  const y = (w: number) => H / 2 - ((w - b.mittel) / b.amplitude) * 105;
  const linie = (werte: number[]) => werte.map((w, i) => `${60 + (i * (B - 70)) / (werte.length - 1)},${y(w)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${B} ${H}`} role="img" aria-label={`${b.name} Soll und Ist`} className="w-full">
      {[b.mittel + b.amplitude, b.mittel, b.mittel - b.amplitude].map((w) => (
        <g key={w}>
          <line x1="60" x2={B - 10} y1={y(w)} y2={y(w)} stroke="var(--border)" />
          <text x="52" y={y(w) + 4} textAnchor="end" fontSize="13" fill="var(--text-muted)">
            {zahl(w)}
          </text>
        </g>
      ))}
      <text x="52" y="12" textAnchor="end" fontSize="13" fill="var(--text-muted)">
        {b.einheit}
      </text>
      <polyline points={linie(soll)} fill="none" stroke="var(--text-muted)" strokeWidth="2" strokeDasharray="7 5" />
      <polyline points={linie(ist)} fill="none" stroke="var(--brand)" strokeWidth="2.5" />
    </svg>
  );
}

export function Regelkreise() {
  const [n, setN] = useState(2);
  const [schlecht, setSchlecht] = useState(false);
  const b = BEISPIELE[n];
  const { soll, ist } = sollIst(b, schlecht ? 0.1 : 0);
  const g = guete(soll, ist);
  const anteil = g.groesste / b.amplitude;
  const haelt = g.r2 >= GRENZE.r2 && anteil <= GRENZE.abweichung;
  return (
    <>
      <Satz>
        Wo es ein Soll und ein Ist gibt, rechnet die Fachlogik die Regelgüte. Die Vorschrift ist für alle Messgrössen
        dieselbe, nur die Einheit ändert sich.
      </Satz>
      <Schrittwahl titel={BEISPIELE.map((e) => e.name)} n={n} waehle={setN} />
      <div className="grid items-start gap-6 lg:grid-cols-[2fr_1fr]">
        <div className="flex min-w-0 flex-col gap-2">
          <Verlauf b={b} soll={soll} ist={ist} />
          <p className="text-sm text-muted">Gestrichelt Soll, durchgezogen Ist. {b.name}: {b.profil}, gezeigt sind zwei Perioden.</p>
        </div>
        <Kachel titel={haelt ? "Hält die Grenzen" : "Reisst die Grenzen"} unter={`${b.name}, ${schlecht ? "schlecht" : "gut"} geregelt`}>
          <Tabelle
            schmal
            name="Regelgüte des Beispiels"
            kopf={["Kennwert", "Wert", "Grenze"]}
            zeilen={[
              ["R²", zahl(g.r2), `≥ ${GRENZE.r2}`],
              ["grösste Abweichung", `${zahl(100 * anteil, 3)} %`, `≤ ${100 * GRENZE.abweichung} %`],
              ["RMSE", `${zahl(g.rmse, 3)} ${b.einheit}`, ""],
              ["MAE", `${zahl(g.mae, 3)} ${b.einheit}`, ""],
            ]}
          />
          <Button onClick={() => setSchlecht(!schlecht)}>{schlecht ? "Gut regeln" : "Schlecht regeln"}</Button>
        </Kachel>
      </div>
      <Tabelle
        name="Geregelte Messgrössen"
        kopf={["Messgrösse", "Soll", "in der Datei", "gerechnet in", "Kollektiv"]}
        zeilen={BEISPIELE.map((e) => [
          e.name,
          `${e.mittel ? `${zahl(e.mittel)} ` : ""}± ${zahl(e.amplitude)} ${e.einheit}, ${e.profil}`,
          e.inDatei,
          e.einheit,
          e.kollektiv,
        ])}
      />
      <p className="text-muted">
        Die Abweichung zählt als Anteil der Soll-Amplitude. Bei konstantem Sollwert, etwa einer gehaltenen Temperatur,
        gibt es keine: R² und der Anteil bleiben leer, es zählen MAE und RMSE. Ganze Messdateien dazu gibt es
        von <Verweis zu="/dateien?pruefstand=P1">P1</Verweis> für die Kraft und von{" "}
        <Verweis zu="/dateien?pruefstand=P5">P5</Verweis> für alles andere.
      </p>
    </>
  );
}
