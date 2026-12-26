"""Die Regeln in der Datenbank: lesen, wie sie gelten, und als Inhalt einer Fassung schreiben.

Eine Fassung steht als JSON in buch.regel. Ohne Prüfstand ist sie die Grundregel eines
Messprogramms, mit Prüfstand eine Ausnahme davon. Gelten tut je Programm und Prüfstand die
freigegebene Fassung.
"""

from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Regel
from pruefdaten_plattform.regeln import Ausnahme, Programm, Regelwerk

FREIGEGEBEN: Final = "freigegeben"


def als_inhalt(p: Programm) -> dict[str, Any]:
    return {
        "gruppe": p.gruppe,
        "kanaele": dict(p.kanaele),
        "pflicht": sorted(p.pflicht),
        "stammdaten": dict(p.stammdaten),
        "einheit": p.einheit,
        "ohne": sorted(p.ohne),
        "feste_einheiten": dict(p.feste_einheiten),
    }


def programm_aus(name: str, inhalt: dict[str, Any]) -> Programm:
    return Programm(
        name=name,
        gruppe=str(inhalt["gruppe"]),
        kanaele={str(k): str(s) for k, s in inhalt["kanaele"].items()},
        pflicht=frozenset(inhalt["pflicht"]),
        stammdaten={str(z): str(q) for z, q in inhalt["stammdaten"].items()},
        einheit=inhalt.get("einheit"),
        ohne=frozenset(inhalt.get("ohne", [])),
        feste_einheiten=dict(inhalt.get("feste_einheiten", {})),
    )


def ausnahme_als_inhalt(a: Ausnahme) -> dict[str, Any]:
    return {
        "kanaele": dict(a.kanaele),
        "ohne": sorted(a.ohne),
        "feste_einheiten": dict(a.feste_einheiten),
    }


def ausnahme_aus(inhalt: dict[str, Any]) -> Ausnahme:
    return Ausnahme(
        kanaele={str(k): str(s) for k, s in inhalt.get("kanaele", {}).items()},
        ohne=frozenset(inhalt.get("ohne", [])),
        feste_einheiten=dict(inhalt.get("feste_einheiten", {})),
    )


def lade_regelwerk(sitzung: Session) -> Regelwerk:
    """Die Regeln, wie sie jetzt gelten. Die Reihenfolge ist fest, entscheiden tut sie nichts:
    Passen zwei Regeln auf eine Datei, geht sie in die Quarantäne."""
    gilt = sitzung.scalars(
        select(Regel).where(Regel.stand == FREIGEGEBEN).order_by(Regel.messprogramm, Regel.id)
    ).all()
    return Regelwerk(
        programme=tuple(programm_aus(r.messprogramm, r.inhalt) for r in gilt if not r.pruefstand),
        ausnahmen={
            (r.messprogramm, r.pruefstand): ausnahme_aus(r.inhalt) for r in gilt if r.pruefstand
        },
        kennungen={(r.messprogramm, r.pruefstand): r.id for r in gilt},
    )
