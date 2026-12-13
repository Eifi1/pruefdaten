import type { ReactNode } from "react";
import { Link } from "react-router";

/** Ein Verweis im Fliesstext oder in einer Tabelle, in der Farbe der Anwendung. */
export function Verweis({ zu, children }: { zu: string; children: ReactNode }) {
  return (
    <Link className="text-brand underline underline-offset-2 hover:no-underline" to={zu}>
      {children}
    </Link>
  );
}
