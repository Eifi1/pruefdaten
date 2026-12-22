import { DevMenu } from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";

import { useIch } from "../api/abfragen";
import { merkeKennwort } from "../api/client";
import { merkePerson, rolleVon, usePersonen } from "../api/entwicklung";

/**
 * Oben in der Leiste die Person wechseln, nur in der lokalen Entwicklung. Die Seite bleibt
 * stehen und liest alles neu. Was die Person darf, entscheidet weiterhin die Schnittstelle.
 */
export default function Entwicklungsmenue() {
  const personen = usePersonen();
  const ich = useIch();
  const zwischenspeicher = useQueryClient();
  if (!personen) return null;
  return (
    <DevMenu
      enabled
      labels={{ roleHeading: "Entwicklung · Person", backTo: (name) => `Zurück zu ${name}` }}
      roles={personen.map((p) => p.name)}
      currentRole={ich.data?.name}
      roleLabel={(name) => {
        const p = personen.find((p) => p.name === name);
        // Der Vorname genügt, sonst schneidet das Menü die Rolle ab
        return p ? `${p.name.split(" ")[0]} · ${rolleVon(p)}` : name;
      }}
      onRole={(name) => {
        const p = personen.find((p) => p.name === name);
        if (!p) return;
        merkeKennwort(p.kennwort);
        merkePerson(p);
        void zwischenspeicher.invalidateQueries();
      }}
    />
  );
}
