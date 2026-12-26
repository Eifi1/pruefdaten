"""Sammelt, wo jemand hinsehen muss.

Was eine Meldung wert ist und wen sie angeht, steht in pruefdaten_plattform.betrieb.meldungen.
Hier steht nur, woher die Angaben kommen.
"""

from collections.abc import Iterator, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Pruefbericht, Vergleich, Versuch, Weitergabe
from pruefdaten_plattform.betrieb import meldungen as b
from pruefdaten_plattform.pruefbericht.ablage import (
    Reihe,
    laeufe_des_vergleichs,
    lage_des_vergleichs,
)
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_plattform.pruefbericht.weitergabe import ausstehende
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.pruefberichte import fassungen_der_reihe, pruefbericht

HOECHSTENS = 50  # je Quelle, die jüngsten zuerst


def meldungen(sitzung: Session, s: m.Stand) -> list[m.Meldung]:
    return [
        *b.aus_der_quarantaene(_in_quarantaene(sitzung)),
        *b.zu_liegen_gebliebenen(s.liegen_geblieben),
        *b.zu_gescheiterten(s.fehlgeschlagen),
        *b.zu_messrechnern(s.messrechner, s.zeit),
        *b.zu_profillaeufen(s.profillaeufe),
        *b.zu_fehlenden(s.mit_loeschvermerk),
        *b.zum_abgleich(
            s.letzter_abgleich.zeit if s.letzter_abgleich else None,
            sitzung.scalars(select(func.min(Datei.eingegangen_am))).one(),
            s.zeit,
        ),
        *b.zur_rechenvorschrift(
            s.installierte_version,
            freigegeben=s.version_freigegeben,
            geprueft=s.dateien.get("geprueft", 0),
        ),
        *_zu_pruefberichten(sitzung),
        *_zu_vergleichen(sitzung),
        *_zu_weitergaben(sitzung),
    ]


def _in_quarantaene(sitzung: Session) -> list[Datei]:
    return list(
        sitzung.scalars(
            select(Datei)
            .where(Datei.status == "quarantaene", ~Datei.deleted)
            .order_by(Datei.eingegangen_am.desc())
            .limit(HOECHSTENS)
        )
    )


def _zu_pruefberichten(sitzung: Session) -> Iterator[m.Meldung]:
    """Jüngste Fassungen zu Dauerläufen, die noch niemand freigegeben hat."""
    juengste = (
        select(func.max(Pruefbericht.nummer))
        .where(Pruefbericht.versuch_id == Versuch.id)
        .correlate(Versuch)
        .scalar_subquery()
    )
    for z in sitzung.execute(
        select(Versuch.id, Versuch.name, Pruefbericht.nummer, Pruefbericht.erstellt_am)
        .join(Versuch, Versuch.id == Pruefbericht.versuch_id)
        .where(Pruefbericht.freigegeben_am.is_(None), Pruefbericht.nummer == juengste)
        .order_by(Pruefbericht.erstellt_am.desc())
        .limit(HOECHSTENS)
    ):
        yield b.zum_entwurf(z.id, z.name, z.nummer, z.erstellt_am)


def _zu_vergleichen(sitzung: Session) -> Iterator[m.Meldung]:
    for v in sitzung.scalars(select(Vergleich).order_by(Vergleich.nummer.desc())):
        lage = lage_des_vergleichs(sitzung, laeufe_des_vergleichs(sitzung, v.id))
        fassungen = fassungen_der_reihe(sitzung, Reihe("vergleich", v.id))
        juengste, kennung = fassungen[0], kennung_des_vergleichs(v.nummer)
        if juengste.grundlage == lage.grundlage:
            if juengste.freigegeben_am is None:
                yield b.zum_vergleichsentwurf(v.id, kennung, juengste.nummer, juengste.erstellt_am)
        # Eine neue Fassung entsteht hier nie von selbst. Gemeldet wird das erst, wenn sie
        # sich erstellen lässt und jemand auf sie wartet
        elif lage.fertig and lage.hindernis is None and _weitergegeben(sitzung, fassungen):
            yield b.zum_ueberholten_vergleich(v.id, kennung)


def _weitergegeben(sitzung: Session, fassungen: Sequence[Pruefbericht]) -> bool:
    return bool(
        sitzung.scalar(
            select(func.count())
            .select_from(Weitergabe)
            .where(Weitergabe.pruefbericht_id.in_([f.id for f in fassungen]))
        )
    )


def _zu_weitergaben(sitzung: Session) -> Iterator[m.Meldung]:
    for a in ausstehende(sitzung):
        _, name = pruefbericht(sitzung, a.gilt.id) or (None, "")
        yield b.zur_weitergabe(
            name.partition("-")[2],
            f"/versuche/{a.gilt.versuch_id}"
            if a.gilt.versuch_id
            else f"/vergleiche/{a.gilt.vergleich_id}",
            a.empfaenger,
            hat=a.hat,
            gilt=a.gilt.nummer,
            seit=a.gilt.freigegeben_am,
        )
