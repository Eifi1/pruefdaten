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
"""

import itertools
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from pruefdaten_datenbank.modelle import (
    Datei,
    DimKanal,
    DimMessdatei,
    DimRegelkreis,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktRegelguete,
    Fassung,
    Pruefstand,
    Versuch,
)
from pruefdaten_datenbank.modelle import Grenze as GrenzeDb
from pruefdaten_fachlogik.verzeichnis import REGELKREISE
from pruefdaten_schnittstelle import modelle as m

STOCKT_NACH_TAKTEN = 3
STOCKT_FRUEHESTENS = timedelta(minutes=10)  # so lange darf ein Lastzyklus ohne Schreiben sein
RUHT_NACH = timedelta(days=1)
HOECHSTENS = 20

GRENZEN = [
    m.Grenze(
        regelkreis=r.name,
        r2_mindestens=r.r2_mindestens,
        abweichung_hoechstens=r.abweichung_hoechstens,
    )
    for r in REGELKREISE
]
_GRENZE = {g.regelkreis: g for g in GRENZEN}


def _zahl(wert: float, stellen: int) -> str:
    """Wie die Oberfläche Zahlen schreibt: Schweizer Schreibweise, mit Punkt."""
    return f"{wert:.{stellen}f}"


def pruefe(
    regelkreis: str,
    r2: float | None,
    abweichung_anteil: float | None,
    grenzen: dict[str, m.Grenze] = _GRENZE,
) -> str | None:
    """Was an der Regelgüte eines Lastzyklus die Grenze verletzt, in Worten. None, wenn nichts."""
    grenze = grenzen.get(regelkreis)
    if grenze is None:
        return None
    teile = []
    if r2 is not None and r2 < grenze.r2_mindestens:
        teile.append(f"R² {_zahl(r2, 4)} unter {_zahl(grenze.r2_mindestens, 4)}")
    if abweichung_anteil is not None and abweichung_anteil > grenze.abweichung_hoechstens:
        teile.append(
            f"grösste Abweichung {_zahl(100 * abweichung_anteil, 1)} % der Amplitude, "
            f"erlaubt {_zahl(100 * grenze.abweichung_hoechstens, 1)} %"
        )
    return f"{regelkreis}: {', '.join(teile)}" if teile else None


def _regelguete(sitzung: Session) -> dict[int, list[tuple[int, str, float | None, float | None]]]:
    """Je Datei die Regelgüte der gültigen Fassung aus ihrer jüngsten Rechnung.

    Als (Datei, Regelkreis, R², grösste Abweichung durch Soll-Amplitude).
    """
    soll = aliased(DimKanal)
    zeilen = sitzung.execute(
        select(
            DimMessdatei.buch_id,
            DimRegelkreis.name,
            FaktRegelguete.r2,
            FaktRegelguete.groesste_abweichung,
            FaktKennwertKanal.minimum,
            FaktKennwertKanal.maximum,
            FaktKennwertDatei.berechnet_am,
        )
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktRegelguete.messdatei_key)
        .join(DimRegelkreis, DimRegelkreis.regelkreis_key == FaktRegelguete.regelkreis_key)
        .join(
            FaktKennwertDatei,
            (FaktKennwertDatei.messdatei_key == FaktRegelguete.messdatei_key)
            & (FaktKennwertDatei.fassung == FaktRegelguete.fassung)
            & (FaktKennwertDatei.version == FaktRegelguete.version),
        )
        .join(soll, soll.signal == DimRegelkreis.soll_signal)
        .join(
            FaktKennwertKanal,
            (FaktKennwertKanal.messdatei_key == FaktRegelguete.messdatei_key)
            & (FaktKennwertKanal.fassung == FaktRegelguete.fassung)
            & (FaktKennwertKanal.version == FaktRegelguete.version)
            & (FaktKennwertKanal.kanal_key == soll.kanal_key),
            isouter=True,
        )
        .where(FaktRegelguete.fassung == DimMessdatei.gueltige_fassung)
        .order_by(FaktKennwertDatei.berechnet_am)
    ).all()
    juengste: dict[tuple[int, str], tuple[float | None, float | None]] = {}
    for datei_id, kreis, r2, abweichung, minimum, maximum, _ in zeilen:
        amplitude = (maximum - minimum) / 2 if minimum is not None and maximum is not None else 0
        anteil = abweichung / amplitude if amplitude > 0 else None
        juengste[(datei_id, kreis)] = (r2, anteil)  # die jüngere Rechnung überschreibt
    je_datei: dict[int, list[tuple[int, str, float | None, float | None]]] = defaultdict(list)
    for (datei_id, kreis), (r2, anteil) in juengste.items():
        je_datei[datei_id].append((datei_id, kreis, r2, anteil))
    return je_datei


# Erst ab so vielen Werten urteilt die Überwachung über einen laufenden Lastzyklus
MINDESTENS_WERTE = 100


def _laufend_verletzt(
    regelguete: list[m.LaufendeRegelguete], grenzen: dict[str, m.Grenze]
) -> str | None:
    """Was an der mitgelesenen Regelgüte eine Grenze reisst, für alle Regelkreise."""
    texte = [
        text
        for r in regelguete
        if r.werte >= MINDESTENS_WERTE
        and (text := pruefe(r.regelkreis, r.r2, r.abweichung_anteil, grenzen))
    ]
    return "; ".join(texte) or None


type Zustand = Literal["laeuft", "stockt", "beendet", "ruht"]


def _zustand(
    jetzt: datetime,
    laufend: m.Laufend | None,
    letzter_start: datetime | None,
    takt: float | None,
    beendet: bool,
) -> tuple[Zustand, datetime | None]:
    if beendet:
        return "beendet", letzter_start
    frist = max(STOCKT_FRUEHESTENS, timedelta(seconds=STOCKT_NACH_TAKTEN * (takt or 0)))
    if laufend is not None:
        return ("laeuft" if jetzt - laufend.geaendert < frist else "stockt"), laufend.geaendert
    if letzter_start is None:
        return "ruht", None
    if jetzt - letzter_start < frist:
        return "laeuft", letzter_start
    return ("stockt" if jetzt - letzter_start < RUHT_NACH else "ruht"), letzter_start


def profillaeufe(
    sitzung: Session, rechner: list[m.Messrechner], jetzt: datetime
) -> list[m.Profillauf]:
    """Je Versuch, wie sein Dauerlauf steht. Der jüngste Versuch eines Prüfstands bekommt
    den Lastzyklus, den sein Messrechner gerade schreibt."""
    gueltig = (
        select(Fassung.groesse_byte)
        .where(Fassung.datei_id == Datei.id)
        .order_by(Fassung.nummer.desc())
        .limit(1)
        .scalar_subquery()
    )
    dateien: dict[int, list[Any]] = defaultdict(list)
    for zeile in sitzung.execute(
        select(Datei.id, Datei.versuch_id, Datei.lastzyklus, Datei.startzeit, gueltig)
        .where(Datei.versuch_id.is_not(None), ~Datei.deleted)
        .order_by(Datei.lastzyklus, Datei.id)
    ):
        dateien[zeile[1]].append(zeile)
    versuche = sitzung.execute(
        select(Versuch, Pruefstand.name).join(Pruefstand, Pruefstand.id == Versuch.pruefstand_id)
    ).all()
    regelguete = _regelguete(sitzung)
    eigene: dict[int, dict[str, m.Grenze]] = defaultdict(dict)
    for g in sitzung.scalars(select(GrenzeDb)):
        eigene[g.versuch_id][g.regelkreis] = m.Grenze(
            regelkreis=g.regelkreis,
            r2_mindestens=g.r2_mindestens,
            abweichung_hoechstens=g.abweichung_hoechstens,
            eigen=True,
        )

    # Der laufende Lastzyklus gehört zum Versuch seines Prüfstands, der zuletzt begann
    laufend_je_stand = {r.pruefstand: r.laufend[0] for r in rechner if r.laufend}
    letzter_beginn = {
        versuch.id: max((z[3] for z in dateien[versuch.id] if z[3] is not None), default=None)
        for versuch, _ in versuche
    }
    juengster: dict[str, int] = {}
    for versuch, stand in versuche:
        beginn = letzter_beginn[versuch.id]
        bisher = letzter_beginn.get(juengster.get(stand, -1))
        if beginn is not None and (bisher is None or beginn > bisher):
            juengster[stand] = versuch.id

    laeufe = []
    for versuch, stand in versuche:
        eigen_dateien = dateien[versuch.id]
        if not eigen_dateien:
            continue
        starts = sorted(z[3] for z in eigen_dateien if z[3] is not None)
        abstaende = [(b - a).total_seconds() for a, b in itertools.pairwise(starts)]
        takt = statistics.median(abstaende) if abstaende else None
        nummern = [z[2] for z in eigen_dateien if z[2] is not None]
        letzter = max(nummern, default=None)
        geplant = versuch.lastzyklen_geplant
        beendet = geplant is not None and letzter is not None and letzter >= geplant
        grenzen = _GRENZE | eigene.get(versuch.id, {})
        roh = laufend_je_stand.get(stand) if juengster.get(stand) == versuch.id else None
        groessen = [z[4] for z in eigen_dateien if z[4]]
        laufend = (
            m.LaufenderLastzyklus(
                **roh.model_dump(),
                anteil=min(roh.groesse_byte / statistics.median(groessen), 0.99)
                if groessen
                else None,
                verletzt=_laufend_verletzt(roh.regelguete, grenzen),
            )
            if roh and not beendet
            else None
        )
        zustand, seit = _zustand(jetzt, laufend, starts[-1] if starts else None, takt, beendet)
        # Ab dem Beginn des letzten Lastzyklus, höchstens einen Takt zurück: Ein Lauf, der
        # nach einer Pause weiterläuft, endet nicht in der Vergangenheit
        ende = (
            max(starts[-1], jetzt - timedelta(seconds=takt))
            + timedelta(seconds=takt * (geplant - letzter))
            if zustand in ("laeuft", "stockt") and starts and takt and geplant and letzter
            else None
        )
        nummer_von = {z[0]: z[2] for z in eigen_dateien}
        verletzt = sorted(
            (
                m.Ueberschreitung(
                    datei_id=datei_id,
                    lastzyklus=nummer_von.get(datei_id),
                    regelkreis=kreis,
                    r2=r2,
                    abweichung_anteil=anteil,
                    text=text,
                )
                for z in eigen_dateien
                for datei_id, kreis, r2, anteil in regelguete.get(z[0], [])
                if (text := pruefe(kreis, r2, anteil, grenzen))
            ),
            key=lambda u: u.lastzyklus or 0,
            reverse=True,
        )
        laeufe.append(
            m.Profillauf(
                versuch_id=versuch.id,
                versuch=versuch.name,
                pruefstand=stand,
                zustand=zustand,
                seit=seit,
                lastzyklen=len(eigen_dateien),
                letzter_lastzyklus=letzter,
                lastzyklen_geplant=geplant,
                erster_start=starts[0] if starts else None,
                letzter_start=starts[-1] if starts else None,
                takt_s=takt,
                voraussichtliches_ende=ende,
                laufend=laufend,
                ueberschreitungen=len(verletzt),
                juengste_ueberschreitungen=verletzt[:HOECHSTENS],
                grenzen=list(grenzen.values()),
            )
        )
    return sorted(laeufe, key=lambda lauf: (lauf.pruefstand, lauf.versuch))
