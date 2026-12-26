"""Die Läufe eines Vergleichs: Auswahl, Daten und der Stand ihrer Prüfberichte."""

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.pruefbericht.daten import (
    Berichtsdaten,
    Kollektiv,
    Regelguete,
    Unpassend,
    Verlauf,
    momentaufnahme,
    sammle_lauf,
)

MINDESTENS = 2
HOECHSTENS = 6  # so viele Linien lassen sich in einem Diagramm noch unterscheiden


@dataclass(frozen=True)
class Lauf:
    name: str
    daten: Berichtsdaten
    pruefbericht: str  # ob es zu diesem Stand einen freigegebenen gibt, als Text
    freigegeben: bool = False  # und als Bedingung


def pruefe_auswahl(versuch_ids: Sequence[int]) -> None:
    """Unpassend bei zu wenigen, zu vielen oder doppelten Läufen."""
    if len(set(versuch_ids)) != len(versuch_ids):
        raise Unpassend("Jeder Lauf kann nur einmal vorkommen")
    if not MINDESTENS <= len(versuch_ids) <= HOECHSTENS:
        raise Unpassend(f"Vergleichen lassen sich {MINDESTENS} bis {HOECHSTENS} Läufe")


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


def kreise(laeufe: Sequence[Lauf]) -> list[tuple[str, list[Regelguete | None]]]:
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


def je_groesse[T: (Verlauf, Kollektiv)](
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


def eine[T](werte: Sequence[T | None]) -> T:
    return next(w for w in werte if w is not None)


def versionen(lauf: Lauf) -> str:
    return ", ".join(v.version for v in lauf.daten.vorschriften)
