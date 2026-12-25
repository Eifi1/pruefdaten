import { Button, type ButtonProps } from "@eifi1/ui-kit";

/**
 * Ein Knopf, der etwas auslöst. Scheitert es, steht der Grund darunter, und der Knopf bleibt
 * bedienbar: Nach einer Korrektur oder einem Ausfall versucht man es einfach noch einmal.
 * (`refused` am Button des ui-kit sperrt ihn, das ist für Gründe, die bleiben.)
 */
export function Knopf({ fehler, ...knopf }: ButtonProps & { fehler?: string }) {
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button {...knopf} />
      {fehler ? (
        <span role="alert" className="max-w-prose text-sm text-danger">
          {fehler}
        </span>
      ) : null}
    </span>
  );
}
