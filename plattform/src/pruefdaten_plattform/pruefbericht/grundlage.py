"""Worauf ein Prüfbericht beruht: Dateien, Fassungen, Versionen, Stammdaten und Grenzen."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Collection
from dataclasses import asdict, dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Grenze, Pruefstand, Versuch
from pruefdaten_fachlogik.verzeichnis import (
    REGELKREISE,
)
from pruefdaten_plattform.nachrechnen import mit_ausstehenden


class NichtsZuBerichten(Exception):
    """Zu diesem Versuch gibt es noch keine freigegebenen Kennwerte."""


@dataclass(frozen=True)
class Gerechnet:
    datei_id: int
    lastzyklus: int | None
    fassung: int
    version: str


@dataclass(frozen=True)
class Grenzpaar:
    r2_mindestens: float
    abweichung_hoechstens: float
    eigen: bool = False


@dataclass(frozen=True)
class Grundlage:
    """Alles, wovon der Inhalt eines Berichts abhängt, ohne die Kennwerte selbst: Die sind
    durch Datei, Fassung und Version bestimmt."""

    stammdaten: dict[str, str | int | None]
    gerechnet: tuple[Gerechnet, ...]
    ohne_kennwerte: tuple[tuple[int, str], ...]  # Dateien und ihr Status
    grenzen: dict[str, Grenzpaar]  # nur für Regelkreise, die der Dauerlauf hat
    steht_aus: bool = False  # eine Datei wird noch nachgerechnet; nicht Teil der Prüfsumme

    @property
    def geplant(self) -> int | None:
        wert = self.stammdaten["lastzyklen_geplant"]
        return wert if isinstance(wert, int) else None

    @property
    def nummern(self) -> set[int]:
        return {g.lastzyklus for g in self.gerechnet if g.lastzyklus is not None}

    @property
    def fehlend(self) -> list[int]:
        """Lastzyklen ohne Kennwerte, bis zum geplanten Ende oder bis zum letzten bekannten."""
        nummern = self.nummern
        ende = max(self.geplant or 0, max(nummern, default=0))
        return [n for n in range(1, ende + 1) if n not in nummern]

    @property
    def fertig(self) -> bool:
        """Alle geplanten Lastzyklen sind ausgewertet, und nichts wartet.

        Auch nicht auf das Nachrechnen nach einer Freigabe: Ein Bericht je nachgerechneter
        Datei wäre sinnlos. Zwei Versionen sind erlaubt, wenn sie hier dasselbe rechnen.
        """
        return (
            self.geplant is not None
            and not self.fehlend
            and not self.steht_aus
            and all(status != "eingegangen" for _, status in self.ohne_kennwerte)
        )

    @property
    def pruefsumme(self) -> str:
        werte = {name: wert for name, wert in asdict(self).items() if name != "steht_aus"}
        inhalt = json.dumps(werte, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(inhalt.encode()).hexdigest()


_GERECHNET = text("""
SELECT versuch_id, datei_id, lastzyklus, fassung, version
FROM kennwerte.sicht_messdatei WHERE versuch_id = ANY(:versuche)
""")

_KREISE = text("""
SELECT DISTINCT versuch_id, regelkreis
FROM kennwerte.sicht_regelguete WHERE versuch_id = ANY(:versuche)
""")


def grundlagen(sitzung: Session, versuch_ids: Collection[int]) -> dict[int, Grundlage]:
    """Je gefragtem Versuch die Grundlage, auf der sein Bericht heute beruhte. Ohne die, die es
    nicht gibt."""
    ids = list(versuch_ids)
    versuche = (
        select(Versuch, Pruefstand)
        .join(Pruefstand, Pruefstand.id == Versuch.pruefstand_id)
        .where(Versuch.id.in_(ids))
    )
    dateien = (
        select(Datei.versuch_id, Datei.id, Datei.status)
        .where(Datei.versuch_id.in_(ids))
        .order_by(Datei.id)
    )
    eigene = select(Grenze).where(Grenze.versuch_id.in_(ids))
    gerechnet: dict[int, list[Gerechnet]] = defaultdict(list)
    for z in sitzung.execute(_GERECHNET, {"versuche": ids}):
        gerechnet[z.versuch_id].append(Gerechnet(z.datei_id, z.lastzyklus, z.fassung, z.version))
    mit_kennwerten = {g.datei_id for liste in gerechnet.values() for g in liste}
    ohne: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for versuch, datei_id, status in sitzung.execute(dateien):
        if versuch is not None and (datei_id not in mit_kennwerten or status != "geprueft"):
            ohne[versuch].append((datei_id, status))
    grenzen: dict[int, dict[str, Grenzpaar]] = defaultdict(dict)
    for g in sitzung.scalars(eigene):
        grenzen[g.versuch_id][g.regelkreis] = Grenzpaar(
            g.r2_mindestens, g.abweichung_hoechstens, eigen=True
        )
    kreise: dict[int, set[str]] = defaultdict(set)
    for z in sitzung.execute(_KREISE, {"versuche": ids}):
        kreise[z.versuch_id].add(z.regelkreis)
    ueblich = {r.name: Grenzpaar(r.r2_mindestens, r.abweichung_hoechstens) for r in REGELKREISE}
    warten = mit_ausstehenden(
        sitzung, {v: [g.datei_id for g in liste] for v, liste in gerechnet.items()}
    )
    return {
        v.id: Grundlage(
            stammdaten={
                "versuch": v.name,
                "pruefstand": stand.name,
                "messprogramm": stand.messprogramm,
                "auftrag": v.auftrag,
                "projekt": v.projekt,
                "pruefling": v.pruefling,
                "lastzyklen_geplant": v.lastzyklen_geplant,
            },
            gerechnet=tuple(sorted(gerechnet[v.id], key=lambda g: g.datei_id)),
            ohne_kennwerte=tuple(ohne[v.id]),
            grenzen={k: g for k, g in ueblich.items() if k in kreise[v.id]} | grenzen[v.id],
            steht_aus=v.id in warten,
        )
        for v, stand in sitzung.execute(versuche)
    }
