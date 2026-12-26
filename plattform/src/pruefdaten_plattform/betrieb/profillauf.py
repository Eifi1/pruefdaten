"""Profillaufüberwachung: wie jeder Dauerlauf steht, und ob seine Regelgüte die Grenzen hält.

Ein Dauerlauf ist ein Versuch, jeder Lastzyklus eine Messdatei. Der Zustand folgt aus den
Startzeiten der Lastzyklen und aus dem Lebenszeichen des Messrechners, das den gerade
geschriebenen Lastzyklus nennt:

  läuft     ein Lastzyklus wird gerade geschrieben, oder der letzte begann vor weniger als
            drei Takten
  stockt    weder noch, aber der Lauf ist nicht zu Ende und der letzte Lastzyklus begann
            vor weniger als einem Tag
  beendet   alle geplanten Lastzyklen sind da
  ruht      sonst

Die Regelgüte zählt je Lastzyklus aus der jüngsten Rechnung der gültigen Fassung, auch
wenn sie noch nicht freigegeben ist: Überwacht wird der Betrieb, nicht ausgewertet.

Bis auf profillaeufe am Schluss kommt hier alles ohne Datenbank aus.
"""

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from pruefdaten_fachlogik.verzeichnis import REGELKREISE
from pruefdaten_plattform.betrieb.laufzahlen import (
    Laufzahlen,
    eigene_grenzen,
    ergaenze,
    laufzahlen,
)
from pruefdaten_plattform.betrieb.messrechner import Laufend, LaufendeRegelguete, Messrechner
from pruefdaten_plattform.grenzen import pruefe

STOCKT_NACH_TAKTEN = 3
STOCKT_FRUEHESTENS = timedelta(minutes=10)  # so lange darf ein Lastzyklus ohne Schreiben sein
RUHT_NACH = timedelta(days=1)
# Erst ab so vielen Werten urteilt die Überwachung über einen laufenden Lastzyklus
MINDESTENS_WERTE = 100

type Zustand = Literal["laeuft", "stockt", "beendet", "ruht"]


class Grenze(BaseModel):
    regelkreis: str
    r2_mindestens: float
    abweichung_hoechstens: float  # Anteil der Soll-Amplitude
    eigen: bool = False  # für diesen Versuch gesetzt, sonst die übliche aus dem Verzeichnis


class Ueberschreitung(BaseModel):
    """Ein Lastzyklus, dessen Regelgüte eine Grenze verletzt."""

    datei_id: int
    lastzyklus: int | None
    regelkreis: str
    r2: float | None
    abweichung_anteil: float | None  # grösste Abweichung durch Soll-Amplitude
    text: str


class LaufenderLastzyklus(Laufend):
    anteil: float | None  # geschätzt aus der Grösse der fertigen Lastzyklen
    verletzt: str | None  # was an der Regelgüte bis jetzt eine Grenze reisst


class Profillauf(BaseModel):
    """Wie ein Dauerlauf steht: läuft, stockt, beendet oder ruht."""

    versuch_id: int
    versuch: str
    pruefstand: str
    zustand: Zustand
    seit: datetime | None  # letztes Lebenszeichen des Laufs: Start oder Schreiben
    lastzyklen: int  # angekommen
    letzter_lastzyklus: int | None
    lastzyklen_geplant: int | None
    erster_start: datetime | None
    letzter_start: datetime | None
    takt_s: float | None  # üblicher Abstand zweier Lastzyklen
    voraussichtliches_ende: datetime | None
    laufend: LaufenderLastzyklus | None
    ueberschreitungen: int
    juengste_ueberschreitungen: list[Ueberschreitung]  # die jüngsten zuerst, höchstens 20
    grenzen: list[Grenze]  # die für diesen Versuch gelten


GRENZEN = [
    Grenze(
        regelkreis=r.name,
        r2_mindestens=r.r2_mindestens,
        abweichung_hoechstens=r.abweichung_hoechstens,
    )
    for r in REGELKREISE
]


def beendet(z: Laufzahlen) -> bool:
    return (
        z.geplant is not None
        and z.letzter_lastzyklus is not None
        and z.letzter_lastzyklus >= z.geplant
    )


def zustand(
    z: Laufzahlen, laufend: Laufend | None, jetzt: datetime
) -> tuple[Zustand, datetime | None]:
    """Wie der Lauf steht, und seit wann man das weiss."""
    if beendet(z):
        return "beendet", z.letzter_start
    frist = max(STOCKT_FRUEHESTENS, timedelta(seconds=STOCKT_NACH_TAKTEN * (z.takt_s or 0)))
    if laufend is not None:
        return ("laeuft" if jetzt - laufend.geaendert < frist else "stockt"), laufend.geaendert
    if z.letzter_start is None:
        return "ruht", None
    seither = jetzt - z.letzter_start
    if seither < frist:
        return "laeuft", z.letzter_start
    return ("stockt" if seither < RUHT_NACH else "ruht"), z.letzter_start


def laufende_je_versuch(
    laeufe: Iterable[Laufzahlen], rechner: Iterable[Messrechner]
) -> dict[int, Laufend]:
    """Zu welchem Versuch gehört, was ein Messrechner gerade schreibt?

    Zu dem seines Prüfstands, der zuletzt begann. Ist der zu Ende, zu keinem: Dann beginnt
    gerade ein neuer Dauerlauf, von dem noch keine Datei da ist.
    """
    juengster: dict[str, tuple[datetime, Laufzahlen]] = {}
    for z in laeufe:
        if z.letzter_start is None:
            continue
        bisher = juengster.get(z.pruefstand)
        if bisher is None or z.letzter_start > bisher[0]:
            juengster[z.pruefstand] = (z.letzter_start, z)
    return {
        juengster[r.pruefstand][1].versuch_id: r.laufend[0]
        for r in rechner
        if r.laufend and r.pruefstand in juengster and not beendet(juengster[r.pruefstand][1])
    }


def voraussichtliches_ende(z: Laufzahlen, steht: Zustand, jetzt: datetime) -> datetime | None:
    """Ab dem Beginn des letzten Lastzyklus, höchstens einen Takt zurück: Ein Lauf, der nach
    einer Pause weiterläuft, endet nicht in der Vergangenheit."""
    if steht not in ("laeuft", "stockt"):
        return None
    if not (z.letzter_start and z.takt_s and z.geplant and z.letzter_lastzyklus):
        return None
    takt = timedelta(seconds=z.takt_s)
    return max(z.letzter_start, jetzt - takt) + takt * (z.geplant - z.letzter_lastzyklus)


def laufend_verletzt(
    regelguete: Iterable[LaufendeRegelguete], grenzen: Mapping[str, Grenze]
) -> str | None:
    """Was an der mitgelesenen Regelgüte eine Grenze reisst, für alle Regelkreise."""
    texte = [
        text
        for r in regelguete
        if r.werte >= MINDESTENS_WERTE
        and (text := pruefe(r.regelkreis, r.r2, r.abweichung_anteil, grenzen))
    ]
    return "; ".join(texte) or None


def beurteile(
    z: Laufzahlen, roh: Laufend | None, grenzen: Mapping[str, Grenze], jetzt: datetime
) -> Profillauf:
    """Der ganze Lauf aus seinen ergänzten Zahlen und dem, was der Messrechner schreibt."""
    steht, seit = zustand(z, roh, jetzt)
    laufend = (
        LaufenderLastzyklus(
            **roh.model_dump(),
            anteil=min(roh.groesse_byte / z.uebliche_groesse, 0.99) if z.uebliche_groesse else None,
            verletzt=laufend_verletzt(roh.regelguete, grenzen),
        )
        if roh
        else None
    )
    # Nur die Regelkreise, die es an diesem Lauf gibt. Weiss man es noch nicht, alle
    vorhanden = z.regelkreise | {k for k, g in grenzen.items() if g.eigen}
    vorhanden |= {r.regelkreis for r in roh.regelguete} if roh else set()
    return Profillauf(
        versuch_id=z.versuch_id,
        versuch=z.versuch,
        pruefstand=z.pruefstand,
        zustand=steht,
        seit=seit,
        lastzyklen=z.lastzyklen,
        letzter_lastzyklus=z.letzter_lastzyklus,
        lastzyklen_geplant=z.geplant,
        erster_start=z.erster_start,
        letzter_start=z.letzter_start,
        takt_s=z.takt_s,
        voraussichtliches_ende=voraussichtliches_ende(z, steht, jetzt),
        laufend=laufend,
        ueberschreitungen=z.verletzungen,
        juengste_ueberschreitungen=[
            Ueberschreitung(
                datei_id=v.datei_id,
                lastzyklus=v.lastzyklus,
                regelkreis=v.regelkreis,
                r2=v.r2,
                abweichung_anteil=v.abweichung_anteil,
                text=pruefe(v.regelkreis, v.r2, v.abweichung_anteil, grenzen) or v.regelkreis,
            )
            for v in z.juengste_verletzungen
        ],
        grenzen=[g for k, g in grenzen.items() if not vorhanden or k in vorhanden],
    )


def grenzen_je_versuch(sitzung: Session, versuche: Iterable[int]) -> dict[int, dict[str, Grenze]]:
    """Die üblichen Grenzen, wo ein Versuch keine eigenen hat."""
    eigene = eigene_grenzen(sitzung)
    ueblich = {g.regelkreis: g for g in GRENZEN}
    return {
        v: ueblich
        | {
            kreis: Grenze(
                regelkreis=kreis,
                r2_mindestens=g.r2_mindestens,
                abweichung_hoechstens=g.abweichung_hoechstens,
                eigen=True,
            )
            for kreis, g in eigene.get(v, {}).items()
        }
        for v in versuche
    }


def profillaeufe(
    sitzung: Session,
    rechner: Collection[Messrechner],
    jetzt: datetime,
    *,
    versuch_id: int | None = None,
    nur_offene: bool = False,
) -> list[Profillauf]:
    """Je Versuch mit Messdateien, wie sein Dauerlauf steht.

    Mit nur_offene bloss die, die laufen oder stocken: So bleibt die Statusseite schnell,
    auch wenn schon Hunderte zu Ende sind.
    """
    alle = laufzahlen(sitzung)
    laufend = laufende_je_versuch(alle, rechner)
    gewaehlt = [
        z
        for z in alle
        if versuch_id in (None, z.versuch_id)
        and (
            not nur_offene
            or zustand(z, laufend.get(z.versuch_id), jetzt)[0] in ("laeuft", "stockt")
        )
    ]
    grenzen = grenzen_je_versuch(sitzung, [z.versuch_id for z in gewaehlt])
    return [
        beurteile(z, laufend.get(z.versuch_id), grenzen[z.versuch_id], jetzt)
        for z in ergaenze(sitzung, gewaehlt, grenzen)
    ]
