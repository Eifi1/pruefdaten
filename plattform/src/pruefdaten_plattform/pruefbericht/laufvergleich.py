"""Vergleich mehrerer Dauerläufe als PDF.

Auf Abruf ist er ein Arbeitsmittel: keine Freigabe, keine Fassungen, nichts wird abgelegt
(erstelle_vergleich). Als Bericht abgelegt hat er eine Kennung und Fassungen, das macht
ablage.py mit dem, was hier steht.

Der zuerst genannte Lauf ist der Bezug, gegen ihn stehen die Abweichungen. Gelesen wird
dasselbe wie für den Prüfbericht (daten.py), für alle Läufe aus einem Stand der Datenbank.
"""

import hashlib
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht
from pruefdaten_plattform.pruefbericht.anhang import Tabelle, als_csv
from pruefdaten_plattform.pruefbericht.daten import (
    Berichtsdaten,
    Kollektiv,
    Punkt,
    Regelguete,
    Unpassend,
    Verlauf,
    bereiche,
    momentaufnahme,
    sammle_lauf,
)
from pruefdaten_plattform.pruefbericht.setzen import (
    achse_der_lastzyklen,
    als_pdf,
    fuelle,
    gekuerzt,
    kennwert,
    prozent,
    stellen,
    verduenne,
    zahl,
    zeit,
)
from pruefdaten_plattform.verbuchen import Sitzungen

VORLAGE = "2"  # der Vorlage vergleichsbericht.tex.j2, bei sichtbaren Änderungen erhöhen
MINDESTENS = 2
HOECHSTENS = 6  # so viele Linien lassen sich in einem Diagramm noch unterscheiden


@dataclass(frozen=True)
class Vergleichsangaben:
    """Ohne kennung ist es die Auswertung auf Abruf, mit kennung eine Fassung des Berichts."""

    vorlage: ClassVar[str] = "angaben-vergleich.tex.j2"

    laeufe: tuple[str, ...]  # nur für den Titel der Auswertung auf Abruf
    erstellt_am: datetime
    erstellt_von: str
    kennung: str | None = None
    nummer: int | None = None
    freigegeben_am: datetime | None = None
    freigegeben_von: str | None = None
    bemerkung: str | None = None

    @property
    def titel(self) -> str:
        if self.kennung is None:
            return f"Vergleich {', '.join(self.laeufe)}"
        entwurf = "" if self.freigegeben_am else " (Entwurf)"
        return f"Vergleichsbericht {self.kennung}, Fassung {self.nummer}{entwurf}"

    @property
    def wer(self) -> str:
        return self.freigegeben_von or self.erstellt_von

    @property
    def stand(self) -> datetime:
        return self.freigegeben_am or self.erstellt_am


def kennung(nummer: int) -> str:
    """So heisst ein abgelegter Vergleich überall: VB-0001."""
    return f"VB-{nummer:04d}"


@dataclass(frozen=True)
class Lauf:
    name: str
    daten: Berichtsdaten
    pruefbericht: str  # ob es zu diesem Stand einen freigegebenen gibt, als Text
    freigegeben: bool = False  # und als Bedingung


@dataclass(frozen=True)
class Zelle:
    text: str
    zusatz: str = ""  # die Abweichung vom Bezug
    betont: bool = False  # anders als im Bezug
    verletzt: bool = False  # ausserhalb der Grenzen


@dataclass(frozen=True)
class Zeile:
    was: str
    zellen: list[Zelle]


@dataclass(frozen=True)
class Reihe:
    lauf: int  # bestimmt Farbe und Zeichen, im ganzen Bericht gleich
    angabe: str
    punkte: list[tuple[float, float]]


@dataclass(frozen=True)
class Diagramm:
    ziel: str
    name: str
    angabe: str  # was über dem Diagramm je Lauf steht
    titel: str
    reihen: list[Reihe]
    grenzen: list[float]  # jede verschiedene einmal
    x_bis: float | None = None  # nur beim Kollektiv, dort zählt die Achse Schwingspiele
    genauigkeit: int | None = None  # feste Nachkommastellen der Achse


# --- Sammeln -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Berichtsstand:
    text: str
    freigegeben: bool  # der letzte freigegebene Prüfbericht zeigt den heutigen Stand


def stand_des_pruefberichts(sitzung: Session, versuch_id: int, grundlage: str) -> Berichtsstand:
    frei = sitzung.scalars(
        select(Pruefbericht)
        .where(Pruefbericht.versuch_id == versuch_id, Pruefbericht.freigegeben_am.is_not(None))
        .order_by(Pruefbericht.nummer.desc())
        .limit(1)
    ).one_or_none()
    if frei is None:
        return Berichtsstand("nicht freigegeben", freigegeben=False)
    heutig = frei.grundlage == grundlage
    seither = "" if heutig else ", Daten seither geändert"
    return Berichtsstand(f"Fassung {frei.nummer} freigegeben{seither}", freigegeben=heutig)


def fehlende_freigabe(versuch: str) -> str:
    return f"Zu {versuch} ist der aktuelle Prüfbericht nicht freigegeben"


def grundlage_des_vergleichs(summen: Sequence[str]) -> str:
    """Aus den Grundlagen der Läufe: Ändert sich eine, ist der Vergleich überholt."""
    return hashlib.sha256("\n".join(summen).encode()).hexdigest()


def sammle_laeufe(sitzungen: Sitzungen, versuch_ids: Sequence[int]) -> list[Lauf]:
    """Die Läufe in der genannten Reihenfolge, alle aus demselben Stand der Datenbank.

    LookupError, wenn es einen nicht gibt; NichtsZuBerichten, wenn einer keine Kennwerte hat.
    """
    with momentaufnahme(sitzungen) as sitzung:
        laeufe = []
        for versuch_id in versuch_ids:
            daten = sammle_lauf(sitzung, versuch_id)
            stand = stand_des_pruefberichts(sitzung, versuch_id, daten.grundlage)
            name = str(daten.stammdaten["versuch"])
            laeufe.append(Lauf(name, daten, stand.text, stand.freigegeben))
    # Zwei Prüfstände dürfen denselben Namen vergeben, hier muss er eindeutig sein
    haeufig = Counter(lauf.name for lauf in laeufe)
    return [
        replace(lauf, name=f"{lauf.name} ({lauf.daten.stammdaten['pruefstand']})")
        if haeufig[lauf.name] > 1
        else lauf
        for lauf in laeufe
    ]


# --- Gegenüberstellen --------------------------------------------------------------------


def _mit_vorzeichen(text: str) -> str:
    """Was auf null gerundet ist, bekommt keins."""
    return text if text.startswith("−") or not text.strip("0.’ %") else f"+{text}"


def _verhaeltnis(wert: float, bezug: float) -> str:
    return _mit_vorzeichen(prozent(wert / bezug - 1)) if bezug else ""


def _differenz(nachkomma: int, einheit: str) -> Callable[[float, float], str]:
    def differenz(wert: float, bezug: float) -> str:
        return f"{_mit_vorzeichen(zahl(wert - bezug, nachkomma))} {einheit}".rstrip()

    return differenz


def _punkte_prozent(wert: float, bezug: float) -> str:
    return f"{_mit_vorzeichen(zahl(100 * (wert - bezug), 1))} %-Punkte"


def _zeile(
    was: str,
    werte: Sequence[float | None],
    form: Callable[[float], str],
    abweichung: Callable[[float, float], str],
) -> Zeile:
    bezug = werte[0]
    return Zeile(
        was,
        [
            Zelle(
                form(w) if w is not None else "–",
                abweichung(w, bezug) if i and w is not None and bezug is not None else "",
            )
            for i, w in enumerate(werte)
        ],
    )


def _kreise(laeufe: Sequence[Lauf]) -> list[tuple[str, list[Regelguete | None]]]:
    """Je Regelkreis, den einer der Läufe hat, die Regelgüte jedes Laufs."""
    namen = dict.fromkeys(r.regelkreis for lauf in laeufe for r in lauf.daten.regelguete)
    return [
        (
            n,
            [
                next((r for r in lauf.daten.regelguete if r.regelkreis == n), None)
                for lauf in laeufe
            ],
        )
        for n in namen
    ]


def _je_groesse[T: (Verlauf, Kollektiv)](
    je_lauf: Sequence[Sequence[T]],
) -> list[tuple[str, str, list[T | None]]]:
    """Je Name und Einheit das Passende aus jedem Lauf. Andere Einheiten kommen nie zusammen."""
    arten = dict.fromkeys((g.name, g.einheit) for groessen in je_lauf for g in groessen)
    return [
        (
            name,
            einheit,
            [
                next((g for g in groessen if (g.name, g.einheit) == (name, einheit)), None)
                for groessen in je_lauf
            ],
        )
        for name, einheit in arten
    ]


def _eine[T](werte: Sequence[T | None]) -> T:
    return next(w for w in werte if w is not None)


def _versionen(lauf: Lauf) -> str:
    return ", ".join(v.version for v in lauf.daten.vorschriften)


def _grenze_r2(r: Regelguete | None) -> str:
    return f"mindestens {zahl(r.grenze.r2_mindestens, 4)}" if r else "–"


def _grenze_abweichung(r: Regelguete | None) -> str:
    return f"höchstens {prozent(r.grenze.abweichung_hoechstens)}" if r else "–"


def kopfdaten(laeufe: Sequence[Lauf]) -> list[Zeile]:
    def zeile(was: str, texte: Sequence[str], *, betone: bool = True) -> Zeile:
        return Zeile(was, [Zelle(t, betont=betone and t != texte[0]) for t in texte])

    def stamm(was: str, feld: str) -> Zeile:
        return zeile(was, [str(lauf.daten.stammdaten[feld] or "–") for lauf in laeufe])

    def umfang(d: Berichtsdaten) -> str:
        geplant = d.stammdaten["lastzyklen_geplant"]
        return f"{zahl(d.ausgewertet)} von {zahl(int(geplant))}" if geplant else zahl(d.ausgewertet)

    grenzen = []
    for _, kreis in _kreise(laeufe):
        name = _eine(kreis).name
        grenzen += [
            zeile(f"Grenze {name}, R²", [_grenze_r2(r) for r in kreis]),
            zeile(f"Grenze {name}, Abweichung", [_grenze_abweichung(r) for r in kreis]),
        ]
    return [
        stamm("Prüfling", "pruefling"),
        stamm("Prüfstand", "pruefstand"),
        stamm("Messprogramm", "messprogramm"),
        stamm("Auftrag", "auftrag"),
        stamm("Projekt", "projekt"),
        zeile("Lastzyklen ausgewertet", [umfang(lauf.daten) for lauf in laeufe], betone=False),
        zeile("Erster Start", [zeit(lauf.daten.erster_start) for lauf in laeufe], betone=False),
        zeile("Rechenvorschrift", [_versionen(lauf) for lauf in laeufe]),
        *grenzen,
        zeile("Prüfbericht", [lauf.pruefbericht for lauf in laeufe], betone=False),
    ]


def _gemeinsam(verlaeufe: Sequence[Verlauf | None]) -> tuple[int, int] | None:
    """Der erste und der letzte Lastzyklus, zu dem jeder Lauf mit diesem Verlauf einen Wert hat."""
    je_lauf = [{n for n, _ in v.punkte} for v in verlaeufe if v]
    nummern = set.intersection(*je_lauf)
    return (min(nummern), max(nummern)) if nummern else None


def _wert_bei(verlauf: Verlauf | None, lastzyklus: int) -> float | None:
    return dict(verlauf.punkte).get(lastzyklus) if verlauf else None


def _zeilen_zum_verlauf(
    name: str, einheit: str, verlaeufe: Sequence[Verlauf | None]
) -> list[Zeile]:
    """Verglichen wird beim selben Lastzyklus. Der letzte eines jeden Laufs wäre bei
    verschieden langen Läufen ein Vergleich von Alt mit Neu."""
    bereich = _gemeinsam(verlaeufe)
    if bereich is None:
        return []
    von, bis = bereich
    am_ende = [_wert_bei(v, bis) for v in verlaeufe]
    # Ein Verhältnis nur, wo es auch im Prüfbericht eines hat (siehe sammle_lauf)
    mit_verhaeltnis = any(v and v.aenderung_anteil is not None for v in verlaeufe)
    bezug = next((w for w in am_ende if w is not None), 0.0)
    zeilen = [
        _zeile(
            f"{name} (Lastzyklus {bis})",
            am_ende,
            lambda w: f"{kennwert(w)} {einheit}",
            _verhaeltnis
            if mit_verhaeltnis
            else _differenz(stellen(bezug), "K" if einheit == "°C" else einheit),
        )
    ]
    if mit_verhaeltnis and von != bis:
        aenderung = [
            ende / anfang - 1 if anfang and ende is not None else None
            for anfang, ende in zip((_wert_bei(v, von) for v in verlaeufe), am_ende, strict=True)
        ]
        zeilen.append(
            _zeile(
                f"{name}, Änderung (Lastzyklus {von} bis {bis})",
                aenderung,
                lambda w: _mit_vorzeichen(prozent(w)),
                _punkte_prozent,
            )
        )
    return zeilen


def kennwerte(laeufe: Sequence[Lauf]) -> list[Zeile]:
    zeilen = [Zeile("Schwingspiele", [Zelle(zahl(lauf.daten.schwingspiele)) for lauf in laeufe])]
    for _, kreis in _kreise(laeufe):
        eine = _eine(kreis)
        zeilen += [
            _zeile(
                f"{eine.name}: kleinstes R²",
                [r.r2_kleinstes[1] if r and r.r2_kleinstes else None for r in kreis],
                lambda w: zahl(w, 4),
                _differenz(4, ""),
            ),
            _zeile(
                f"{eine.name}: grösste Abweichung",
                [r.abweichung_groesste[1] if r and r.abweichung_groesste else None for r in kreis],
                prozent,
                _punkte_prozent,
            ),
            _zeile(
                f"{eine.name}: RMSE, Mittel",
                [r.rmse_mittel if r else None for r in kreis],
                lambda w, einheit=eine.einheit: f"{kennwert(w)} {einheit}",  # type: ignore[misc]
                _verhaeltnis,
            ),
            Zeile(
                f"{eine.name}: ausserhalb der Grenzen",
                [
                    Zelle(
                        f"{zahl(len(r.ausserhalb))} von {zahl(r.lastzyklen)}",
                        verletzt=bool(r.ausserhalb),
                    )
                    if r
                    else Zelle("–")
                    for r in kreis
                ],
            ),
        ]
    for name, einheit, verlaeufe in _je_groesse([lauf.daten.verlaeufe for lauf in laeufe]):
        zeilen += _zeilen_zum_verlauf(name, einheit, verlaeufe)
    for name, einheit, kollektive in _je_groesse([lauf.daten.kollektive for lauf in laeufe]):
        zeilen.append(
            _zeile(
                f"{name}: grösste Schwingbreite",
                [k.stufen[0].schwingbreite if k and k.stufen else None for k in kollektive],
                lambda w, einheit=einheit: f"{zahl(w)} {einheit}",  # type: ignore[misc]
                _verhaeltnis,
            )
        )
    return zeilen


def hinweise(laeufe: Sequence[Lauf]) -> list[Zelle]:
    """Was man wissen muss, bevor man die Läufe vergleicht. Betont ist, was dagegen spricht."""
    ergebnis = []
    versionen = {v.version for lauf in laeufe for v in lauf.daten.vorschriften}
    if len(versionen) > 1:
        ergebnis.append(
            Zelle(
                "Gerechnet mit verschiedenen Rechenvorschriften: Unterschiede können auch "
                "daher kommen.",
                betont=True,
            )
        )
    else:
        ergebnis.append(Zelle(f"Alle gerechnet mit der Rechenvorschrift {versionen.pop()}."))
    for _, kreis in _kreise(laeufe):
        vorhanden = [r for r in kreis if r]
        name = vorhanden[0].name
        if len(vorhanden) < len(kreis):
            ergebnis.append(
                Zelle(f"Regelgüte {name}: nicht für alle Läufe vorhanden.", betont=True)
            )
        if len({(_grenze_r2(r), _grenze_abweichung(r)) for r in vorhanden}) > 1:
            text = (
                f"Verschiedene Grenzen der Regelgüte {name}: «Ausserhalb der Grenzen» heisst "
                "nicht bei allen dasselbe."
            )
            ergebnis.append(Zelle(text, betont=True))
        elif len(vorhanden) > 1:
            ergebnis.append(Zelle(f"Regelgüte {name}: überall dieselben Grenzen."))
    if len({lauf.daten.ausgewertet for lauf in laeufe}) > 1:
        ergebnis.append(
            Zelle(
                "Verschieden viele Lastzyklen: Verläufe sind beim letzten verglichen, den alle "
                "haben. Regelgüte und Kollektiv zählen den ganzen Lauf."
            )
        )
    for name, _, verlaeufe in _je_groesse([lauf.daten.verlaeufe for lauf in laeufe]):
        if _gemeinsam(verlaeufe) is None:
            ergebnis.append(
                Zelle(f"{name}: Kein Lastzyklus kommt in allen Läufen vor.", betont=True)
            )
    ergebnis += [
        Zelle(f"{lauf.name}: ohne Kennwerte Lastzyklus {gekuerzt(lauf.daten.fehlend)}.")
        for lauf in laeufe
        if lauf.daten.fehlend
    ]
    return ergebnis


# --- Fassungen ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Abweichung:
    was: str
    lauf: str
    vorher: str
    jetzt: str


@dataclass(frozen=True)
class SeitDerLetzten:
    """Was der Vergleich anders zeigt als in seiner letzten freigegebenen Fassung."""

    nummer: int
    freigegeben_am: str
    freigegeben_von: str
    werte_gleich: bool  # alle Kennwerte, so wie sie in der Tabelle stehen
    angaben: list[Abweichung] = field(default_factory=list)
    werte: list[Abweichung] = field(default_factory=list)


def inhalt_des_vergleichs(laeufe: Sequence[Lauf]) -> dict[str, Any]:
    """Was zu einer Fassung abgelegt wird, damit die nächste sich damit vergleichen kann."""
    return {
        "laeufe": [{"name": lauf.name, "grundlage": lauf.daten.grundlage} for lauf in laeufe],
        "kopfdaten": [asdict(z) for z in kopfdaten(laeufe)],
        "kennwerte": [asdict(z) for z in kennwerte(laeufe)],
        "hinweise": [h.text for h in hinweise(laeufe)],
    }


def _abweichungen(alt: dict[str, Any], neu: dict[str, Any], teil: str) -> list[Abweichung]:
    """Zelle für Zelle. Die Läufe und ihre Reihenfolge sind in jeder Fassung dieselben."""
    vorher, jetzt = (
        {z["was"]: [c["text"] for c in z["zellen"]] for z in d[teil]} for d in (alt, neu)
    )
    leer = ["–"] * len(neu["laeufe"])
    return [
        Abweichung(was, lauf["name"], a, b)
        for was in dict.fromkeys([*jetzt, *vorher])
        for lauf, a, b in zip(
            neu["laeufe"], vorher.get(was, leer), jetzt.get(was, leer), strict=True
        )
        if a != b
    ]


def seit_der_letzten(
    alt: dict[str, Any],
    neu: dict[str, Any],
    nummer: int,
    freigegeben_am: str,
    freigegeben_von: str,
) -> SeitDerLetzten:
    werte = _abweichungen(alt, neu, "kennwerte")
    return SeitDerLetzten(
        nummer=nummer,
        freigegeben_am=freigegeben_am,
        freigegeben_von=freigegeben_von,
        werte_gleich=not werte,
        angaben=_abweichungen(alt, neu, "kopfdaten"),
        werte=werte,
    )


# --- Diagramme ---------------------------------------------------------------------------


def _grenzen(
    werte: Sequence[float | None], form: Callable[[float], str]
) -> tuple[list[float], list[str]]:
    """Die verschiedenen Grenzen, und je Lauf ein Zusatz, wenn nicht für alle dieselbe gilt.

    An den Linien selbst stünde kein Name sicher: Zwei Grenzen liegen oft dicht beisammen.
    """
    verschiedene = sorted({w for w in werte if w is not None})
    if len(verschiedene) == 1:
        return verschiedene, ["" for _ in werte]
    return verschiedene, [f", Grenze {form(w)}" if w is not None else "" for w in werte]


def _fein(punkte: Sequence[Punkt], faktor: float = 1.0) -> list[tuple[float, float]]:
    return [(n, w * faktor) for n, w in verduenne(punkte)]


def diagramme(laeufe: Sequence[Lauf]) -> list[Diagramm]:
    ergebnis = []
    for schluessel, kreis in _kreise(laeufe):
        name = _eine(kreis).name
        if any(r and r.r2 for r in kreis):
            grenzen, zusatz = _grenzen(
                [r.grenze.r2_mindestens if r else None for r in kreis], lambda w: zahl(w, 4)
            )
            ergebnis.append(
                Diagramm(
                    ziel=f"regelguete-{schluessel}-r2",
                    name=f"Regelgüte {name}: R²",
                    angabe="Kleinster Wert je Lauf",
                    titel="R² je Lastzyklus: wie gut der Istwert dem Sollwert folgt. "
                    "Gestrichelt die Grenze",
                    reihen=[
                        Reihe(
                            i,
                            zahl(r.r2_kleinstes[1], 4) + zusatz[i] if r and r.r2_kleinstes else "–",
                            _fein(r.r2) if r else [],
                        )
                        for i, r in enumerate(kreis)
                    ],
                    grenzen=grenzen,
                    genauigkeit=4,
                )
            )
        if any(r and r.abweichung for r in kreis):
            grenzen, zusatz = _grenzen(
                [r.grenze.abweichung_hoechstens if r else None for r in kreis], prozent
            )
            ergebnis.append(
                Diagramm(
                    ziel=f"regelguete-{schluessel}-abweichung",
                    name=f"Regelgüte {name}: grösste Abweichung",
                    angabe="Grösster Wert je Lauf",
                    titel="Grösste Abweichung je Lastzyklus in % der Soll-Amplitude. "
                    "Gestrichelt die Grenze",
                    reihen=[
                        Reihe(
                            i,
                            prozent(r.abweichung_groesste[1]) + zusatz[i]
                            if r and r.abweichung_groesste
                            else "–",
                            _fein(r.abweichung, 100) if r else [],
                        )
                        for i, r in enumerate(kreis)
                    ],
                    grenzen=[100 * w for w in grenzen],
                )
            )
    for nr, (name, einheit, verlaeufe) in enumerate(
        _je_groesse([lauf.daten.verlaeufe for lauf in laeufe]), 1
    ):
        ergebnis.append(
            Diagramm(
                ziel=f"verlauf-{nr}",
                name=f"Verlauf: {name}",
                angabe=f"Erster und letzter Wert je Lauf in {einheit}",
                titel=f"{name} in {einheit}",
                reihen=[
                    Reihe(
                        i,
                        f"{kennwert(v.erster[1])} bis {kennwert(v.letzter[1])}" if v else "–",
                        _fein(v.punkte) if v else [],
                    )
                    for i, v in enumerate(verlaeufe)
                ],
                grenzen=[],
            )
        )
    for nr, (name, einheit, kollektive) in enumerate(
        _je_groesse([lauf.daten.kollektive for lauf in laeufe]), 1
    ):
        verschieden = len({k.messdateien for k in kollektive if k}) > 1
        ergebnis.append(
            Diagramm(
                ziel=f"kollektiv-{nr}",
                name=f"Kollektiv {name}",
                angabe="Schwingspiele je Lauf, gezählt mit Rainflow",
                titel=f"Schwingbreite in {einheit}, so oft erreicht oder überschritten"
                + (". Mehr Lastzyklen schieben eine Linie nach rechts" if verschieden else ""),
                reihen=[
                    Reihe(
                        i,
                        f"{zahl(k.summe)} in {zahl(k.messdateien)} Messdateien" if k else "–",
                        [(float(n), breite) for n, breite in k.summenlinie] if k else [],
                    )
                    for i, k in enumerate(kollektive)
                ],
                grenzen=[],
                x_bis=max(10, *(1.3 * k.summe for k in kollektive if k)),
            )
        )
    return ergebnis


# --- PDF ---------------------------------------------------------------------------------


def anhang(laeufe: Sequence[Lauf]) -> list[Tabelle]:
    """Dieselben Tabellen wie im Prüfbericht, alle Läufe untereinander."""
    return [
        replace(
            erste,
            kopf=("Versuch", *erste.kopf),
            zeilen=[
                (lauf.name, *zeile)
                for lauf in laeufe
                for tabelle in lauf.daten.tabellen
                if tabelle.datei == erste.datei
                for zeile in tabelle.zeilen
            ],
        )
        for erste in laeufe[0].daten.tabellen
    ]


def als_tex(
    laeufe: Sequence[Lauf],
    beigelegt: Sequence[Tabelle],
    aenderungen: dict[str, Any] | None = None,
) -> str:
    """Der Vergleich als TeX. Kennung, Fassung und Freigabe stehen in angaben.tex.

    aenderungen gibt es nur in einer Fassung (seit_der_letzten).
    """
    nummern = [n for lauf in laeufe for v in lauf.daten.verlaeufe for n, _ in v.punkte]
    nummern += [n for lauf in laeufe for r in lauf.daten.regelguete for n, _ in r.r2]
    d: dict[str, Any] = {
        "laeufe": [lauf.name for lauf in laeufe],
        "kopfdaten": kopfdaten(laeufe),
        "hinweise": hinweise(laeufe),
        "kennwerte": kennwerte(laeufe),
        "diagramme": diagramme(laeufe),
        "herkunft": [
            {
                "name": lauf.name,
                "vorschriften": _versionen(lauf),
                "messdateien": sum(v.messdateien for v in lauf.daten.vorschriften),
                "nachgeliefert": gekuerzt(
                    bereiche(sorted({n for n, _ in lauf.daten.nachgeliefert}))
                ),
                "grundlage": lauf.daten.grundlage,
            }
            for lauf in laeufe
        ],
        "achse": achse_der_lastzyklen(nummern),
        "aenderungen": aenderungen,
    }
    return fuelle(
        "vergleichsbericht.tex.j2",
        d=d,
        anhang=[(t.datei, t.inhalt) for t in beigelegt],
        vorlage=VORLAGE,
    )


def pruefe_auswahl(versuch_ids: Sequence[int]) -> None:
    """Unpassend bei zu wenigen, zu vielen oder doppelten Läufen."""
    if len(set(versuch_ids)) != len(versuch_ids):
        raise Unpassend("Jeder Lauf kann nur einmal vorkommen")
    if not MINDESTENS <= len(versuch_ids) <= HOECHSTENS:
        raise Unpassend(f"Vergleichen lassen sich {MINDESTENS} bis {HOECHSTENS} Läufe")


def erstelle_vergleich(
    sitzungen: Sitzungen,
    versuch_ids: Sequence[int],
    wer: str,
    *,
    jetzt: datetime | None = None,
) -> tuple[str, bytes]:
    """Name und Inhalt des PDF auf Abruf. Der erste genannte Lauf ist der Bezug.

    Unpassend wie pruefe_auswahl, sonst wie sammle_laeufe und als_pdf.
    """
    pruefe_auswahl(versuch_ids)
    laeufe = sammle_laeufe(sitzungen, versuch_ids)
    beigelegt = anhang(laeufe)
    namen = tuple(lauf.name for lauf in laeufe)
    pdf = als_pdf(
        als_tex(laeufe, beigelegt),
        Vergleichsangaben(namen, jetzt or datetime.now(UTC), wer),
        {t.datei: als_csv(t) for t in beigelegt},
    )
    return f"vergleich-{'-'.join(namen)}.pdf", pdf
