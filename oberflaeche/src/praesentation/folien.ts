// Die Reihenfolge der Folien. Der Name steht in der Adresse: /architektur/objektspeicher.
import type { ComponentType } from "react";

import type { FolienDaten } from "./Bausteine";
import { Aendern } from "./FolieAendern";
import { Datenbank, Freigabe, Nachsehen, Pruefbericht, Rechnung, Stoerungen, Untersuchung, Zustaende } from "./FolienDaten";
import { Ablage, Anfang, Architektur, Uebergabe, Ursprung, WegEinerDatei } from "./FolienWeg";
import { Auslegung, Maschinen } from "./FolienServer";
import { Rainflow } from "./Rainflow";
import { Regelkreise } from "./Regelkreise";

export interface Folie {
  name: string;
  titel: string;
  Inhalt: ComponentType<FolienDaten>;
}

export const FOLIEN: Folie[] = [
  { name: "anfang", titel: "Vom Prüfstand zum Kennwert", Inhalt: Anfang },
  { name: "ursprung", titel: "Woher die Daten kommen", Inhalt: Ursprung },
  { name: "knoten", titel: "Die Knoten und ihre Verbindungen", Inhalt: Architektur },
  { name: "weg", titel: "Der Weg einer Messdatei", Inhalt: WegEinerDatei },
  { name: "uebergabe", titel: "Übergabe: sicher vom Messrechner weg", Inhalt: Uebergabe },
  { name: "objektspeicher", titel: "Was im Objektspeicher liegt", Inhalt: Ablage },
  { name: "status", titel: "Der Status einer Datei", Inhalt: Zustaende },
  { name: "untersuchung", titel: "Die Untersuchung: von der Datei zu Signalen", Inhalt: Untersuchung },
  { name: "rechnung", titel: "Vom Signal zum Kennwert", Inhalt: Rechnung },
  { name: "regelguete", titel: "Regelgüte: Soll gegen Ist", Inhalt: Regelkreise },
  { name: "rainflow", titel: "Schwingspiele zählen", Inhalt: Rainflow },
  { name: "datenbank", titel: "Die Datenbank", Inhalt: Datenbank },
  { name: "freigabe", titel: "Welche Kennwerte gelten", Inhalt: Freigabe },
  { name: "aendern", titel: "Eine Rechenvorschrift ändern", Inhalt: Aendern },
  { name: "pruefbericht", titel: "Der Prüfbericht", Inhalt: Pruefbericht },
  { name: "server", titel: "Welcher Server macht was", Inhalt: Maschinen },
  { name: "auslegung", titel: "Was die Server aushalten müssen", Inhalt: Auslegung },
  { name: "stoerungen", titel: "Wenn etwas ausfällt", Inhalt: Stoerungen },
  { name: "nachsehen", titel: "Selbst nachsehen", Inhalt: Nachsehen },
];
