import { DevMenu } from "@eifi1/ui-kit";
import { useQueryClient } from "@tanstack/react-query";

import { useIch } from "../api/abfragen";
import { type LokalePerson, rolleVon, werde } from "../api/anmeldung";

/**
 * Oben in der Leiste die Person wechseln, nur in der lokalen Entwicklung. Die Seite bleibt
 * stehen und liest alles neu. Was die Person darf, entscheidet weiterhin die Schnittstelle.
 */
export default function Entwicklungsmenue({ personen }: { personen: LokalePerson[] }) {
  const ich = useIch();
  const zwischenspeicher = useQueryClient();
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
        werde(p);
        void zwischenspeicher.invalidateQueries();
      }}
    />
  );
}
