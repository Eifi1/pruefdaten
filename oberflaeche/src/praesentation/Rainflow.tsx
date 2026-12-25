// Rainflow an einem kleinen Beispiel. Die Zahlen sind mit der Fachlogik nachgerechnet:
// schwingspiele([0, 6, -2, 3, -6, 4] kN, Hysterese 1 kN).
import { useState } from "react";

import { Satz, Schrittwahl, Tabelle } from "./Bausteine";

const UMKEHR = [0, 6, -2, 3, -6, 4];
const RESIDUUM = [0, 6, -6, 4];
const SCHWINGSPIELE: [von: number, nach: number][] = [
  [-2, 3],
  [4, 0],
  [-6, 6],
];

const SCHRITTE = [
  { titel: "Signal", text: "Die Kraft über der Zeit, mit etwas Rauschen." },
  { titel: "Umkehrpunkte", text: "Übrig bleiben die Stellen, an denen das Signal um mehr als eine Klassenbreite zurückläuft. Das Rauschen ist weg." },
  { titel: "Vier Punkte", text: "Die Spanne von −2 nach 3 liegt innerhalb ihrer beiden Nachbarn. Sie ist ein geschlossenes Schwingspiel und wird entnommen." },
  { titel: "Residuum", text: "Der Rest wird zweimal hintereinander gelegt, als liefe der Lastzyklus weiter. So schliessen auch 4 nach 0 und die grösste Schleife von −6 nach 6." },
  { titel: "Kollektiv", text: "Jedes Schwingspiel zählt in der Zelle seiner Klassen von und nach. Diese Matrizen lassen sich über alle Lastzyklen addieren." },
] as const;

const B = 760;
const H = 300;
const y = (kn: number) => H / 2 - kn * 20;

function linie(werte: readonly number[], von = 0, bis = B): string {
  const schritt = (bis - von - 60) / (werte.length - 1);
  return werte.map((w, i) => `${von + 30 + i * schritt},${y(w)}`).join(" ");
}

/** Das Signal zwischen den Umkehrpunkten, mit Rauschen, das kleiner ist als die Hysterese. */
function verrauscht(): number[] {
  const je = 24;
  return Array.from({ length: (UMKEHR.length - 1) * je + 1 }, (_, i) => {
    const k = Math.min(Math.floor(i / je), UMKEHR.length - 2);
    const t = (1 - Math.cos((Math.PI * (i - k * je)) / je)) / 2;
    return UMKEHR[k] + (UMKEHR[k + 1] - UMKEHR[k]) * t + 0.28 * Math.sin(i * 2.4) * Math.sin(i * 0.9);
  });
}

function Achse() {
  return (
    <>
      {[-6, 0, 6].map((kn) => (
        <g key={kn}>
          <line x1="30" x2={B - 10} y1={y(kn)} y2={y(kn)} stroke="var(--border)" />
          <text x="24" y={y(kn) + 4} textAnchor="end" fontSize="12" fill="var(--text-muted)">
            {kn}
          </text>
        </g>
      ))}
      <text x="4" y="14" fontSize="12" fill="var(--text-muted)">
        kN
      </text>
    </>
  );
}

function Punkte({ werte, hervor }: { werte: readonly number[]; hervor?: number[] }) {
  return linie(werte)
    .split(" ")
    .map((p, i) => {
      const [px, py] = p.split(",").map(Number);
      const an = hervor?.includes(i);
      return (
        <g key={p}>
          <circle cx={px} cy={py} r={an ? 7 : 5} fill={an ? "var(--warning)" : "var(--brand)"} />
          <text x={px + 10} y={werte[i] >= 0 ? py - 8 : py + 18} fontSize="14" fill="var(--text-primary)">
            {werte[i]}
          </text>
        </g>
      );
    });
}

function Matrix() {
  const klassen = Array.from({ length: 14 }, (_, i) => i - 7);
  const s = 20;
  const x0 = (B - klassen.length * s) / 2;
  return (
    <>
      {klassen.flatMap((von, zeile) =>
        klassen.map((nach, spalte) => {
          const voll = SCHWINGSPIELE.some(([a, b]) => a === von && b === nach);
          return (
            <rect
              key={`${von}/${nach}`}
              x={x0 + spalte * s}
              y={10 + zeile * s}
              width={s - 2}
              height={s - 2}
              fill={voll ? "var(--brand)" : von === nach ? "var(--bg-active)" : "var(--bg-surface-2)"}
            />
          );
        }),
      )}
      <text x={x0 - 12} y={H / 2} textAnchor="end" fontSize="14" fill="var(--text-muted)">
        von, −7 bis 7 kN ↓
      </text>
      <text x={x0 + klassen.length * s + 10} y="24" fontSize="14" fill="var(--text-muted)">
        nach, −7 bis 7 kN →
      </text>
    </>
  );
}

function Bild({ n }: { n: number }) {
  const strich = { fill: "none", stroke: "var(--brand)", strokeWidth: 2 } as const;
  if (n === 4) return <Matrix />;
  if (n === 3) {
    const doppelt = [...RESIDUUM, ...RESIDUUM];
    return (
      <>
        <Achse />
        <polyline points={linie(doppelt)} {...strich} />
        <Punkte werte={doppelt} hervor={[2, 3, 4, 5]} />
      </>
    );
  }
  return (
    <>
      <Achse />
      <polyline points={linie(verrauscht())} {...strich} opacity={n === 0 ? 1 : 0.25} />
      {n > 0 ? <polyline points={linie(UMKEHR)} {...strich} /> : null}
      {n > 0 ? <Punkte werte={UMKEHR} hervor={n === 2 ? [2, 3] : undefined} /> : null}
    </>
  );
}

export function Rainflow() {
  const [n, setN] = useState(0);
  return (
    <>
      <Satz>Wie oft und wie stark wurde das Bauteil belastet? Dafür zählt Rainflow geschlossene Schleifen im Signal.</Satz>
      <Schrittwahl titel={SCHRITTE.map((s) => s.titel)} n={n} waehle={setN} />
      <div className="grid items-start gap-6 lg:grid-cols-[2fr_1fr]">
        <div className="flex min-w-0 flex-col gap-3">
          <svg viewBox={`0 0 ${B} ${H}`} role="img" aria-label={`Rainflow, ${SCHRITTE[n].titel}`} className="w-full">
            <Bild n={n} />
          </svg>
          <p className="min-h-20" aria-live="polite">
            {SCHRITTE[n].text}
          </p>
        </div>
        {n < 2 ? (
          <p className="text-muted">Noch ist nichts gezählt.</p>
        ) : (
        <Tabelle
          name="Gezählte Schwingspiele"
          kopf={["von", "nach", "Breite", "Mittelwert"]}
          zeilen={SCHWINGSPIELE.slice(0, n === 2 ? 1 : 3).map(([von, nach]) =>
            [von, nach, Math.abs(nach - von), (von + nach) / 2].map((w) => `${w.toLocaleString("de-CH")} kN`),
          )}
        />
        )}
      </div>
    </>
  );
}
