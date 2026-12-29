"""FE-Rechnungen mit dem Stand ihres Fortschritts."""

from typing import Any

from sqlalchemy import Row, Select, and_, func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import FeFeld, FeInkrement, FeIteration, FeRechnung, FeZustand
from pruefdaten_datenbank.werte import FeNetz
from pruefdaten_plattform.fe.mitlesen import GRENZE_KORREKTUR_PROZENT, GRENZE_RESTKRAFT_PROZENT
from pruefdaten_plattform.fe.modell import NETZE, Eingaben, lage, modellzeit_gesamt
from pruefdaten_schnittstelle import modelle as m

HOECHSTENS = 100


def _mit_stand() -> Select[*tuple[Any, ...]]:
    erreicht = (
        select(func.max(FeInkrement.modellzeit))
        .where(FeInkrement.rechnung_id == FeRechnung.id, FeInkrement.konvergiert)
        .scalar_subquery()
    )
    iterationen = (
        select(func.count()).where(FeIteration.rechnung_id == FeRechnung.id).scalar_subquery()
    )
    return select(FeRechnung, func.coalesce(erreicht, 0.0), iterationen)


def _aus(zeile: Row[*tuple[Any, ...]]) -> m.FeRechnungAus:
    r: FeRechnung = zeile[0]
    eingaben = Eingaben(r.weg_mm, r.rueckweg_mm, r.netz, r.kleinste_weite)
    return m.FeRechnungAus(
        id=r.id,
        name=r.name,
        weg_mm=r.weg_mm,
        rueckweg_mm=r.rueckweg_mm,
        netz=r.netz,
        kleinste_weite=r.kleinste_weite,
        status=r.status,
        solver=r.solver,
        rechnet_auf=r.rechnet_auf,
        fehler=r.fehler,
        angelegt_am=r.angelegt_am,
        angelegt_von=r.angelegt_von,
        begonnen_am=r.begonnen_am,
        gemeldet_am=r.gemeldet_am,
        beendet_am=r.beendet_am,
        abbruch_von=r.abbruch_von,
        schritte=len(eingaben.wege),
        modellzeit=zeile[1],
        modellzeit_gesamt=modellzeit_gesamt(r.rueckweg_mm),
        iterationen=zeile[2],
    )


def rechnungen(s: Session) -> list[m.FeRechnungAus]:
    """Die jüngsten Rechnungen, die neuste zuerst."""
    return [
        _aus(z) for z in s.execute(_mit_stand().order_by(FeRechnung.id.desc()).limit(HOECHSTENS))
    ]


def _inkrement(i: FeInkrement, z: FeZustand | None) -> m.FeInkrementAus:
    return m.FeInkrementAus(
        nummer=i.nummer,
        schritt=i.schritt,
        inkrement=i.inkrement,
        versuch=i.versuch,
        konvergiert=i.konvergiert,
        iterationen=i.iterationen,
        modellzeit=i.modellzeit,
        schrittzeit=i.schrittzeit,
        weite=i.weite,
        zeit=i.zeit,
        zustand=None if z is None else m.FeZustandAus.model_validate(z),
    )


def _knoten(netz: FeNetz, iterationen: list[FeIteration]) -> m.FeKnoten | None:
    if not iterationen or (nummer := iterationen[-1].restkraft_knoten) is None:
        return None
    x, y, z = lage(netz, nummer)
    return m.FeKnoten(nummer=nummer, x=x, y=y, z=z)


def verlauf(s: Session, rechnung_id: int) -> m.FeVerlauf | None:
    zeile = s.execute(_mit_stand().where(FeRechnung.id == rechnung_id)).one_or_none()
    if zeile is None:
        return None
    rechnung = _aus(zeile)
    iterationen = list(
        s.scalars(
            select(FeIteration)
            .where(FeIteration.rechnung_id == rechnung_id)
            .order_by(FeIteration.nummer)
        )
    )
    inkremente = s.execute(
        select(FeInkrement, FeZustand)
        .outerjoin(
            FeZustand,
            and_(
                FeZustand.rechnung_id == FeInkrement.rechnung_id,
                FeZustand.nummer == FeInkrement.nummer,
            ),
        )
        .where(FeInkrement.rechnung_id == rechnung_id)
        .order_by(FeInkrement.nummer)
    )
    felder = s.scalars(
        select(FeFeld).where(FeFeld.rechnung_id == rechnung_id).order_by(FeFeld.schritt)
    )
    return m.FeVerlauf(
        rechnung=rechnung,
        iterationen=[m.FeIterationAus.model_validate(i) for i in iterationen],
        inkremente=[_inkrement(i, z) for i, z in inkremente],
        felder=[
            m.FeFeldAus(
                schritt=f.schritt,
                modellzeit=f.modellzeit,
                je_reihe=NETZE[rechnung.netz][0] + 1,
                punkte=[m.FePunkt.model_validate(p) for p in f.punkte],
            )
            for f in felder
        ],
        groesste_restkraft=_knoten(rechnung.netz, iterationen),
        grenze_restkraft_prozent=GRENZE_RESTKRAFT_PROZENT,
        grenze_korrektur_prozent=GRENZE_KORREKTUR_PROZENT,
    )
