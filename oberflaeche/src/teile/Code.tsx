// Quelltext zum Lesen, mit Zeilennummern und einem hervorgehobenen Bereich.
// Vorläufig: Das ui-kit bekommt dafür einen eigenen Baustein (mit Farben für Python und dem
// Vergleich zweier Fassungen). Sobald er da ist, ersetzt er diesen hier.
import { useEffect, useRef } from "react";

export function Code({
  text,
  name,
  hervor,
}: {
  text: string;
  /** Wofür der Bereich steht, für Bildschirmleser */
  name: string;
  /** Erste und letzte Zeile, ab 1 */
  hervor?: readonly [number, number];
}) {
  const erste = useRef<HTMLSpanElement>(null);
  const [von, bis] = hervor ?? [0, -1];

  useEffect(() => {
    erste.current?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [text, von]);

  const zeilen = text.replace(/\n$/, "").split("\n");
  const stellen = String(zeilen.length).length;
  return (
    <section
      aria-label={`Quelltext ${name}`}
      // Rollt waagrecht, darum mit der Tastatur erreichbar
      tabIndex={0}
      className="max-h-[70vh] overflow-auto rounded-control border border-subtle bg-surface-2 py-2 font-mono text-[13px] leading-5 focus:outline-none focus-visible:ring-2 focus-visible:ring-focus-ink"
    >
      <pre className="min-w-max">
        {zeilen.map((zeile, i) => {
          const nr = i + 1;
          const markiert = nr >= von && nr <= bis;
          return (
            <span
              key={nr}
              ref={nr === von ? erste : undefined}
              data-zeile={nr}
              className={`flex border-l-4 pr-4 ${markiert ? "border-brand bg-brand/10" : "border-transparent"}`}
            >
              <span aria-hidden className="w-[calc(var(--stellen)*1ch+1.5rem)] shrink-0 select-none pr-4 text-right text-muted" style={{ "--stellen": stellen } as React.CSSProperties}>
                {nr}
              </span>
              <code className="whitespace-pre">{zeile || " "}</code>
            </span>
          );
        })}
      </pre>
    </section>
  );
}
