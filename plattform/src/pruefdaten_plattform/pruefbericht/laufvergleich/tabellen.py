"""Die Läufe nebeneinander: Kopfdaten, Kennwerte und worauf zu achten ist."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pruefdaten_plattform.pruefbericht.daten import (
    Berichtsdaten,
    Regelguete,
    Verlauf,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.laeufe import (
    Lauf,
    eine,
    je_groesse,
    kreise,
    versionen,
)
from pruefdaten_plattform.pruefbericht.setzen import (
    gekuerzt,
    kennwert,
    prozent,
    stellen,
    zahl,
    zeit,
)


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
    for _, kreis in kreise(laeufe):
        name = eine(kreis).name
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
        zeile("Rechenvorschrift", [versionen(lauf) for lauf in laeufe]),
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
    for _, kreis in kreise(laeufe):
        regelkreis = eine(kreis)
        zeilen += [
            _zeile(
                f"{regelkreis.name}: kleinstes R²",
                [r.r2_kleinstes[1] if r and r.r2_kleinstes else None for r in kreis],
                lambda w: zahl(w, 4),
                _differenz(4, ""),
            ),
            _zeile(
                f"{regelkreis.name}: grösste Abweichung",
                [r.abweichung_groesste[1] if r and r.abweichung_groesste else None for r in kreis],
                prozent,
                _punkte_prozent,
            ),
            _zeile(
                f"{regelkreis.name}: RMSE, Mittel",
                [r.rmse_mittel if r else None for r in kreis],
                lambda w, einheit=regelkreis.einheit: f"{kennwert(w)} {einheit}",  # type: ignore[misc]
                _verhaeltnis,
            ),
            Zeile(
                f"{regelkreis.name}: ausserhalb der Grenzen",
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
    for name, einheit, verlaeufe in je_groesse([lauf.daten.verlaeufe for lauf in laeufe]):
        zeilen += _zeilen_zum_verlauf(name, einheit, verlaeufe)
    for name, einheit, kollektive in je_groesse([lauf.daten.kollektive for lauf in laeufe]):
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
    for _, kreis in kreise(laeufe):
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
    for name, _, verlaeufe in je_groesse([lauf.daten.verlaeufe for lauf in laeufe]):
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
