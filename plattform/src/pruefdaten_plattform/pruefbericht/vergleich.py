"""Was sich in einem Prüfbericht gegenüber der letzten freigegebenen Fassung geändert hat.

Verglichen werden die abgelegten Daten der beiden Fassungen, nicht die Datenbank: Sie zeigt
nur den heutigen Stand. So sieht, wer freigibt, ob mehr als die Rechenvorschrift neu ist.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from pruefdaten_plattform.pruefbericht.setzen import prozent, stellen, zahl

_STAMMDATEN = {
    "versuch": "Versuch",
    "pruefling": "Prüfling",
    "auftrag": "Auftrag",
    "projekt": "Projekt",
    "pruefstand": "Prüfstand",
    "messprogramm": "Messprogramm",
    "lastzyklen_geplant": "Geplante Lastzyklen",
}


@dataclass(frozen=True)
class Angabe:
    was: str
    vorher: str
    jetzt: str


@dataclass(frozen=True)
class Reihe:
    """Eine Grösse, Lastzyklus für Lastzyklus verglichen."""

    name: str
    verglichen: int
    geaendert: int
    neu: int  # nur in dieser Fassung
    weggefallen: int  # nur in der früheren
    lastzyklus: int | None  # wo die Änderung am grössten ist
    vorher: str | None
    jetzt: str | None


@dataclass(frozen=True)
class Aenderungen:
    nummer: int  # die Fassung, mit der verglichen wird
    freigegeben_am: str
    freigegeben_von: str
    angaben: list[Angabe]  # nur, was sich geändert hat
    reihen: list[Reihe]
    werte_gleich: bool


def _gleich(a: float | None, b: float | None) -> bool:
    """Gleich bis auf Rundung in den letzten Stellen einer Gleitkommazahl."""
    if a is None or b is None:
        return a is b
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _unterscheidbar(a: float, b: float, ab: int, faktor: float = 1.0) -> tuple[str, str]:
    """Beide Zahlen mit so vielen Stellen, dass man den Unterschied sieht."""
    for n in range(ab, 13):
        paar = zahl(a * faktor, n), zahl(b * faktor, n)
        if paar[0] != paar[1]:
            break
    return paar


def _je_lastzyklus(punkte: list[list[float]]) -> dict[tuple[int, int], float]:
    """Werte nach Lastzyklus. Hat einer mehrere Dateien, zählt auch deren Reihenfolge."""
    bisher: dict[int, int] = defaultdict(int)
    werte = {}
    for lastzyklus, wert in punkte:
        nummer = int(lastzyklus)
        werte[nummer, bisher[nummer]] = wert
        bisher[nummer] += 1
    return werte


def _reihe(
    name: str,
    einheit: str,
    vorher: list[list[float]],
    jetzt: list[list[float]],
    *,
    ab_stellen: int | None = None,
    faktor: float = 1.0,
) -> Reihe:
    alt, neu = _je_lastzyklus(vorher), _je_lastzyklus(jetzt)
    gemeinsam = alt.keys() & neu.keys()
    anders = sorted(k for k in gemeinsam if not _gleich(alt[k], neu[k]))
    groesste = max(anders, key=lambda k: abs(neu[k] - alt[k]), default=None)
    paar = None
    if groesste is not None:
        a, b = alt[groesste], neu[groesste]
        ab = stellen(b) if ab_stellen is None else ab_stellen
        paar = [f"{text} {einheit}".rstrip() for text in _unterscheidbar(a, b, ab, faktor)]
    return Reihe(
        name=name,
        verglichen=len(gemeinsam),
        geaendert=len(anders),
        neu=len(neu.keys() - alt.keys()),
        weggefallen=len(alt.keys() - neu.keys()),
        lastzyklus=groesste[0] if groesste else None,
        vorher=paar[0] if paar else None,
        jetzt=paar[1] if paar else None,
    )


def _reihen(alt: dict[str, Any], neu: dict[str, Any]) -> list[Reihe]:
    ergebnis = []
    kreise = [{r["regelkreis"]: r for r in d["regelguete"]} for d in (alt, neu)]
    for kreis in kreise[0] | kreise[1]:
        a, b = (k.get(kreis) for k in kreise)
        name = (b or a or {})["name"]
        for feld, titel, einheit, ab, faktor in (
            ("r2", "R²", "", 4, 1),
            ("abweichung", "grösste Abweichung", "%", 1, 100),
        ):
            punkte = [seite[feld] if seite else [] for seite in (a, b)]
            ergebnis.append(
                _reihe(f"Regelgüte {name}: {titel}", einheit, *punkte, ab_stellen=ab, faktor=faktor)
            )
    verlaeufe = [{v["name"]: v for v in d["verlaeufe"]} for d in (alt, neu)]
    for name in verlaeufe[0] | verlaeufe[1]:
        a, b = (v.get(name) for v in verlaeufe)
        punkte = [seite["punkte"] if seite else [] for seite in (a, b)]
        ergebnis.append(_reihe(f"Verlauf: {name}", (b or a or {})["einheit"], *punkte))
    return ergebnis


def _kollektive(alt: dict[str, Any], neu: dict[str, Any]) -> list[Angabe]:
    ergebnis = []
    kollektive = [{k["name"]: k for k in d["kollektive"]} for d in (alt, neu)]
    for name in kollektive[0] | kollektive[1]:
        a, b = (k.get(name) for k in kollektive)
        if (a and a["stufen"]) == (b and b["stufen"]):
            continue
        texte = [f"{zahl(k['summe'])} Schwingspiele" if k else "–" for k in (a, b)]
        if texte[0] == texte[1]:
            texte[1] += ", anders auf die Stufen verteilt"
        ergebnis.append(Angabe(f"Kollektiv {name}", *texte))
    return ergebnis


def _regelguete(alt: dict[str, Any], neu: dict[str, Any]) -> tuple[list[Angabe], list[Angabe]]:
    """Geänderte Grenzen und geänderte Ergebnisse daraus."""
    grenzen, ergebnisse = [], []
    vorher = {r["regelkreis"]: r for r in alt["regelguete"]}
    for b in neu["regelguete"]:
        a = vorher.get(b["regelkreis"])
        if a is None:
            continue
        alt_g, neu_g = a["grenze"], b["grenze"]
        for titel, vorher_wert, jetzt_wert in (
            ("R²", *(f"mindestens {zahl(g['r2_mindestens'], 4)}" for g in (alt_g, neu_g))),
            (
                "Abweichung",
                *(f"höchstens {prozent(g['abweichung_hoechstens'])}" for g in (alt_g, neu_g)),
            ),
        ):
            if vorher_wert != jetzt_wert:
                grenzen.append(Angabe(f"Grenze {titel} {b['name']}", vorher_wert, jetzt_wert))
        if len(a["ausserhalb"]) != len(b["ausserhalb"]):
            texte = [f"{zahl(len(r['ausserhalb']))} von {zahl(r['lastzyklen'])}" for r in (a, b)]
            ergebnisse.append(Angabe(f"Regelgüte {b['name']}: ausserhalb der Grenzen", *texte))
        if not _gleich(a["rmse_mittel"], b["rmse_mittel"]):
            paar = _unterscheidbar(a["rmse_mittel"], b["rmse_mittel"], stellen(b["rmse_mittel"]))
            ergebnisse.append(
                Angabe(f"RMSE {b['name']}, Mittel", *(f"{w} {b['einheit']}" for w in paar))
            )
    return grenzen, ergebnisse


def vergleiche(
    alt: dict[str, Any],
    neu: dict[str, Any],
    *,
    nummer: int,
    freigegeben_am: str,
    freigegeben_von: str,
) -> Aenderungen:
    """Vergleicht die abgelegten Daten zweier Fassungen (Berichtsdaten.als_json)."""

    def geaendert(was: str, vorher: object, jetzt: object) -> list[Angabe]:
        texte = ["–" if w in (None, "") else str(w) for w in (vorher, jetzt)]
        return [Angabe(was, *texte)] if texte[0] != texte[1] else []

    grundlagen: list[Angabe] = []
    for feld, was in _STAMMDATEN.items():
        grundlagen += geaendert(was, alt["stammdaten"][feld], neu["stammdaten"][feld])
    versionen = [", ".join(v["version"] for v in d["vorschriften"]) for d in (alt, neu)]
    grundlagen += geaendert("Rechenvorschrift", *versionen)
    grenzen, ergebnisse = _regelguete(alt, neu)
    grundlagen += grenzen
    grundlagen += geaendert("Ausgewertete Lastzyklen", alt["ausgewertet"], neu["ausgewertet"])
    grundlagen += geaendert("Lastzyklen ohne Kennwerte", alt["fehlend"], neu["fehlend"])
    ohne = [len(d["ohne_kennwerte"]) for d in (alt, neu)]
    grundlagen += geaendert("Dateien ohne Kennwerte", *ohne)
    nachgeliefert = [
        ", ".join(f"{n} (Fassung {f})" for n, f in d["nachgeliefert"]) for d in (alt, neu)
    ]
    grundlagen += geaendert("Nachgelieferte Lastzyklen", *nachgeliefert)

    if alt["schwingspiele"] != neu["schwingspiele"]:
        ergebnisse += geaendert(
            "Schwingspiele", zahl(alt["schwingspiele"]), zahl(neu["schwingspiele"])
        )
    ergebnisse += _kollektive(alt, neu)
    reihen = _reihen(alt, neu)
    return Aenderungen(
        nummer=nummer,
        freigegeben_am=freigegeben_am,
        freigegeben_von=freigegeben_von,
        angaben=grundlagen + ergebnisse,
        reihen=reihen,
        werte_gleich=not ergebnisse
        and not any(r.geaendert or r.neu or r.weggefallen for r in reihen),
    )
