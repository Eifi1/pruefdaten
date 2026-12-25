import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { schnittstelle, stelleAuf } from "../test/hilfen";
import { AENDERUNG, auswahlZu, FAELLE } from "./aendern";
import { ARCHITEKTUR, WEGSCHRITTE } from "./architektur";
import { DATENBANK, ZUSTAENDE } from "./datenbank";
import { FOLIEN } from "./folien";
import { type Graph, kantenName, kette, KNOTEN_BREITE, KNOTEN_HOEHE } from "./graph";
import { Praesentation } from "./Praesentation";
import { mitQuelltext, RECHNUNG } from "./rechnung";
import { BEISPIELE, GRENZE, guete, sollIst } from "./regelkreise";
import { bedarf, SERVER } from "./server";

const STAND = {
  dateien: { geprueft: 40, quarantaene: 2 },
  belegt_byte: 1_500_000,
  mit_loeschvermerk: 1,
  installierte_version: "1.0.0",
  version_freigegeben: true,
  weg: { im_speicher: 43, quittiert: 43, erkannt: 41, gerechnet: 40, sichtbar: 40, abgeholt: 39, lokal_geloescht: 7, mehrere_fassungen: 3 },
};

function oeffne(weg: string) {
  schnittstelle({ "GET /api/stand": STAND });
  return stelleAuf(
    <Routes>
      <Route path="architektur/:folie?" element={<Praesentation />} />
    </Routes>,
    weg,
  );
}

const titel = () => screen.getByRole("heading", { level: 1 }).textContent;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Schaubilder", () => {
  const graphen: [string, Graph][] = [
    ["Architektur", ARCHITEKTUR],
    ["Rechnung", RECHNUNG],
    ["Datenbank", DATENBANK],
    ["Zustände", ZUSTAENDE],
    ["Server", SERVER],
    ["Änderung", AENDERUNG],
  ];
  it.each(graphen)("%s: jede Kante verbindet zwei Knoten, jede kommt einmal vor", (_, g) => {
    const ids = g.knoten.map((k) => k.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const k of g.kanten) expect(ids).toEqual(expect.arrayContaining([k.von, k.nach]));
    const namen = g.kanten.map(kantenName);
    expect(new Set(namen).size).toBe(namen.length);
  });

  it.each(graphen)("%s: die Knoten liegen im Bild und überdecken sich nicht", (_, g) => {
    for (const a of g.knoten) {
      const ha = a.hoehe ?? KNOTEN_HOEHE;
      expect(a.x + KNOTEN_BREITE).toBeLessThanOrEqual(g.breite);
      expect(a.y + ha).toBeLessThanOrEqual(g.hoehe);
      for (const b of g.knoten) {
        if (a === b) continue;
        const nebeneinander = Math.abs(a.x - b.x) >= KNOTEN_BREITE;
        const untereinander = a.y + ha <= b.y || b.y + (b.hoehe ?? KNOTEN_HOEHE) <= a.y;
        expect(nebeneinander || untereinander, `${a.id} und ${b.id}`).toBe(true);
      }
    }
  });

  it("nennt im Weg nur Knoten und Kanten, die es in der Architektur gibt", () => {
    const knoten = ARCHITEKTUR.knoten.map((k) => k.id);
    const kanten = ARCHITEKTUR.kanten.map(kantenName);
    for (const s of WEGSCHRITTE) {
      expect(knoten).toEqual(expect.arrayContaining(s.knoten));
      expect(kanten).toEqual(expect.arrayContaining(s.kanten));
    }
  });

  it.each(FAELLE.map((f) => [f.name, f] as const))("%s: der Weg der Änderung folgt den Kanten", (_, f) => {
    const { knoten, kanten } = auswahlZu(f);
    expect(AENDERUNG.knoten.map((k) => k.id)).toEqual(expect.arrayContaining([...knoten]));
    expect(AENDERUNG.kanten.map(kantenName)).toEqual(expect.arrayContaining([...kanten]));
  });

  it("findet, woraus ein Kennwert entsteht, ohne die Nachbarzweige", () => {
    const { knoten } = kette(RECHNUNG, "arbeit");
    expect([...knoten].sort()).toEqual(["arbeit", "f_datei", "geschwindigkeit", "kraft", "leistung"]);
  });

  it("verweist von jeder Rechnung auf ihren Quelltext", () => {
    const rechnungen = mitQuelltext(RECHNUNG, "1.0.0").knoten.filter((k) => k.art === "ablauf");
    expect(rechnungen.map((k) => k.verweis?.zu)).toContain("/rechenvorschriften/1.0.0?kennwert=regelguete");
    expect(rechnungen.every((k) => k.verweis)).toBe(true);
  });
});

describe("Beispiele", () => {
  it.each(BEISPIELE.map((b) => [b.name, b] as const))("%s hält gut geregelt die Grenzen und reisst sie schlecht geregelt", (_, b) => {
    const urteil = (fehler: number) => {
      const { soll, ist } = sollIst(b, fehler);
      const g = guete(soll, ist);
      return g.r2 >= GRENZE.r2 && g.groesste / b.amplitude <= GRENZE.abweichung;
    };
    expect([urteil(0), urteil(0.1)]).toEqual([true, false]);
  });

  it("rechnet die Regelgüte wie von Hand: Abweichung B cos über Amplitude A sin", () => {
    const winkel = Array.from({ length: 100 }, (_, i) => (2 * Math.PI * i) / 100);
    const soll = winkel.map((w) => 100 + 80 * Math.sin(w));
    const g = guete(soll, soll.map((s, i) => s + 4 * Math.cos(winkel[i])));
    expect(g.groesste).toBeCloseTo(4);
    expect(g.rmse).toBeCloseTo(4 / Math.SQRT2);
    expect(g.r2).toBeCloseTo(1 - (4 / 80) ** 2);
  });

  it("rechnet, was die Server aushalten müssen", () => {
    const b = bedarf(10, 1, 30);
    expect(b.dateienJeTag).toBe(28_800);
    expect(b.byteJeTag).toBeCloseTo(28.8e9);
    expect(b.byteJeMessrechner).toBeCloseTo(40.32e9);
  });
});

describe("Präsentation", () => {
  it.each(FOLIEN.map((f) => [f.name, f.titel]))("zeigt die Folie %s", (name, erwartet) => {
    oeffne(`/architektur/${name}`);
    expect(titel()).toBe(erwartet);
  });

  it("blättert mit Knöpfen, Tasten und Auswahl und hält an den Enden", () => {
    oeffne("/architektur");
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(titel()).toBe(FOLIEN[0].titel);
    fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
    expect(titel()).toBe(FOLIEN[1].titel);
    fireEvent.keyDown(window, { key: "PageDown" });
    expect(titel()).toBe(FOLIEN[2].titel);
    fireEvent.keyDown(window, { key: "ArrowLeft", altKey: true });
    expect(titel()).toBe(FOLIEN[2].titel);
    fireEvent.keyDown(window, { key: "End" });
    expect(titel()).toBe(FOLIEN.at(-1)?.titel);
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(titel()).toBe(FOLIEN.at(-1)?.titel);
  });

  it("lässt die Pfeiltasten in der Auswahl der Folie in Ruhe", () => {
    oeffne("/architektur");
    const auswahl = screen.getByRole("combobox", { name: "Folie wählen" });
    fireEvent.keyDown(auswahl, { key: "ArrowRight" });
    expect(titel()).toBe(FOLIEN[0].titel);
    fireEvent.change(auswahl, { target: { value: "5" } });
    expect(titel()).toBe(FOLIEN[5].titel);
  });

  it("führt eine unbekannte Folie an den Anfang", () => {
    oeffne("/architektur/gibt-es-nicht");
    expect(titel()).toBe(FOLIEN[0].titel);
  });

  it("zeigt Zahlen der laufenden Anlage und bleibt ohne sie lesbar", async () => {
    oeffne("/architektur/anfang");
    expect(screen.getAllByText("–")).toHaveLength(4);
    expect(await screen.findByText("43")).toBeTruthy();
    expect(screen.getByText("1.5 MB")).toBeTruthy();
  });

  it("erklärt einen Knoten auf Klick und mit der Eingabetaste", () => {
    oeffne("/architektur/knoten");
    fireEvent.click(screen.getByRole("button", { name: "Fachlogik" }));
    expect(screen.getByText(/bekommt Zahlenreihen/)).toBeTruthy();
    const eingang = screen.getByRole("button", { name: "Eingang" });
    fireEvent.keyDown(eingang, { key: "Enter" });
    expect(eingang.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText(/Sie ist nur der Anstoss/)).toBeTruthy();
  });

  it("geht den Weg einer Datei Schritt für Schritt", () => {
    oeffne("/architektur/weg");
    fireEvent.click(screen.getByRole("button", { name: "Nächster Schritt" }));
    expect(screen.getByText(/rechnet die SHA-256 und lädt hoch/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /10\. Aufräumen/ }));
    fireEvent.click(screen.getByRole("button", { name: "Von vorn" }));
    expect(screen.getByText(/schreibt unter .tmp/)).toBeTruthy();
  });

  it("zeigt je Anlass, was eine Änderung durchläuft", () => {
    oeffne("/architektur/aendern");
    expect(screen.getByText("Freigeben, nachrechnen")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Falsche Rechnung/ }));
    expect(screen.getByText(/Zuerst ein Test, der den Fehler zeigt/)).toBeTruthy();
    expect(screen.getByRole("group", { name: "Ein erfundener Fehler" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Übrige Anwendung/ }));
    expect(screen.queryByText("Freigeben, nachrechnen")).toBeNull();
  });

  it("zeigt, wann ein Regelkreis die Grenzen reisst", () => {
    oeffne("/architektur/regelguete");
    fireEvent.click(screen.getByRole("button", { name: /Temperatur/ }));
    expect(screen.getByText("Hält die Grenzen")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Schlecht regeln" }));
    expect(screen.getByText("Reisst die Grenzen")).toBeTruthy();
  });

  it("zählt im Beispiel zum Rainflow drei Schwingspiele", () => {
    oeffne("/architektur/rainflow");
    fireEvent.click(screen.getByRole("button", { name: /4\. Residuum/ }));
    const tabelle = within(screen.getByRole("table"));
    expect(tabelle.getAllByRole("row")).toHaveLength(4);
    expect(tabelle.getByText("12 kN")).toBeTruthy();
  });
});
