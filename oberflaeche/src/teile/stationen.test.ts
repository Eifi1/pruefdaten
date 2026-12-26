import { describe, expect, test } from "vitest";

import type { Schemas } from "../api/client";
import { stationen } from "./stationen";

const RECHNER: Schemas["Messrechner"] = {
  pruefstand: "P1",
  letzter_kontakt: "2026-12-19T09:59:00Z",
  unlesbar: false,
  laufend: [],
  wartet_auf_hochladen: 0,
  wartend: [],
  wartet_auf_quittung: 0,
  lokal_vorhanden: 4,
  freier_platz_byte: 880e9,
  aufbewahrung_tage: 14,
  lokal_geloescht: 0,
};

const GESUND: Schemas["Stand"] = {
  zeit: "2026-12-19T10:00:00Z",
  dateien: { geprueft: 4 },
  mit_loeschvermerk: 0,
  rueckstau: 0,
  fehlgeschlagen: [],
  messrechner: [RECHNER],
  liegen_geblieben: [],
  meldungen: [],
  letzter_abgleich: null,
  belegt_byte: 4e6,
  installierte_version: "1.0.0",
  version_freigegeben: true,
  nicht_nachgerechnet: 0,
  profillaeufe: [],
  weg: {
    im_speicher: 4,
    mehrere_fassungen: 0,
    quittiert: 4,
    erkannt: 4,
    messprogramme: 1,
    gerechnet: 4,
    in_untersuchung: 0,
    sichtbar: 4,
    freigegeben_seit: "2026-12-13T01:57:55Z",
    abgeholt: 4,
    lokal_geloescht: 0,
  },
};

const zustand = (s: Schemas["Stand"]) => Object.fromEntries(stationen(s).map((st) => [st.key, st.state]));

describe("der Weg aller Messdateien", () => {
  test("ist bis zum Abholen durch, gelöscht wird nach der Frist", () => {
    expect(zustand(GESUND)).toEqual({
      messrechner: "done",
      hochgeladen: "done",
      verbucht: "done",
      erkannt: "done",
      gerechnet: "done",
      freigegeben: "done",
      quittung: "done",
      geloescht: "pending",
    });
    expect(stationen(GESUND).find((st) => st.key === "quittung")?.time).toBe("4 von 4");
  });

  test("zeigt, wo Dateien hängen, mit Verweis in die Liste", () => {
    const s: Schemas["Stand"] = {
      ...GESUND,
      zeit: "2026-12-20T10:00:00Z", // P1 schweigt seit einem Tag
      dateien: { geprueft: 3, quarantaene: 1 },
      rueckstau: 2,
      weg: { ...GESUND.weg, im_speicher: 6, quittiert: 6, erkannt: 3, gerechnet: 3, sichtbar: 3 },
    };
    const st = Object.fromEntries(stationen(s).map((x) => [x.key, x]));

    expect(st.messrechner.state).toBe("warning");
    expect(st.messrechner.hinweise[0].text).toBe("1 ohne Kontakt");
    expect(st.erkannt.hinweise).toContainEqual({ text: "1 in Quarantäne", verweis: "/dateien?status=quarantaene" });
    expect(st.gerechnet.state).toBe("active");
    expect(st.gerechnet.hinweise).toContainEqual({ text: "2 warten", verweis: "/dateien?status=eingegangen" });
    // Zwei Quittungen liegen bereit, und der Messrechner schweigt: Das fällt auf
    expect([st.quittung.state, st.quittung.time]).toEqual(["warning", "4 von 6"]);
  });

  test("meldet eine nicht freigegebene Version mit Verweis", () => {
    const st = stationen({ ...GESUND, version_freigegeben: false, weg: { ...GESUND.weg, sichtbar: 0 } });
    const frei = st.find((x) => x.key === "freigegeben");

    expect(frei?.state).toBe("warning");
    expect(frei?.hinweise).toEqual([{ text: "Version 1.0.0 nicht freigegeben", verweis: "/rechenvorschriften" }]);
  });
});
