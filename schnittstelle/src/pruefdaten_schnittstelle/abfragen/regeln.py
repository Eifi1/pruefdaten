"""Die Regeln der Klassifizierung, wie sie gelten und wie sie waren."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Regel
from pruefdaten_fachlogik.verzeichnis import KANAELE, KLASSIERUNGEN
from pruefdaten_plattform import regeln
from pruefdaten_plattform.einheiten import UMRECHNUNG
from pruefdaten_plattform.regelpflege import ohne_zuordnung
from pruefdaten_plattform.regelwerk import ausnahme_aus, programm_aus
from pruefdaten_schnittstelle import modelle as m


def _herkunft(r: Regel) -> m.Fassungsangaben:
    return m.Fassungsangaben(
        id=r.id,
        fassung=r.fassung,
        freigegeben_von=r.freigegeben_von,
        freigegeben_am=r.freigegeben_am,
        bemerkung=r.bemerkung,
    )


def _nach_signal(kanaele: dict[str, str]) -> dict[str, str]:
    """JSONB behält die Reihenfolge nicht. Gelesen wird in der der Signale, die Zeit zuerst."""
    rang = {s: i for i, s in enumerate(regeln.SIGNALE)}
    return dict(sorted(kanaele.items(), key=lambda e: (rang.get(e[1], len(rang)), e[0])))


def _nach_stammdaten(stammdaten: dict[str, str]) -> dict[str, str]:
    rang = {s: i for i, s in enumerate(regeln.STAMMDATEN)}
    return dict(sorted(stammdaten.items(), key=lambda e: (rang.get(e[0], len(rang)), e[0])))


def _geordnet(inhalt: dict[str, Any]) -> dict[str, Any]:
    geordnet = dict(inhalt)
    if "kanaele" in geordnet:
        geordnet["kanaele"] = _nach_signal(geordnet["kanaele"])
    if "stammdaten" in geordnet:
        geordnet["stammdaten"] = _nach_stammdaten(geordnet["stammdaten"])
    return geordnet


def regel_fassung(r: Regel) -> m.RegelFassung:
    grund = r.pruefstand is None
    return m.RegelFassung(
        id=r.id,
        messprogramm=r.messprogramm,
        pruefstand=r.pruefstand,
        fassung=r.fassung,
        stand=r.stand,  # type: ignore[arg-type]
        grundregel=m.GrundregelInhalt.model_validate(_geordnet(r.inhalt)) if grund else None,
        ausnahme=None if grund else m.AusnahmeInhalt.model_validate(_geordnet(r.inhalt)),
        vorgeschlagen_von=r.vorgeschlagen_von,
        vorgeschlagen_am=r.vorgeschlagen_am,
        freigegeben_von=r.freigegeben_von,
        freigegeben_am=r.freigegeben_am,
        bemerkung=r.bemerkung,
    )


def regel_fassungen(
    sitzung: Session, messprogramm: str, pruefstand: str | None
) -> list[m.RegelFassung]:
    gleich = Regel.pruefstand.is_(None) if pruefstand is None else Regel.pruefstand == pruefstand
    return [
        regel_fassung(r)
        for r in sitzung.scalars(
            select(Regel)
            .where(Regel.messprogramm == messprogramm, gleich)
            .order_by(Regel.fassung.desc())
        )
    ]


def lesart(gelesen: regeln.Lesart) -> m.Lesart:
    return m.Lesart(
        programm=gelesen.programm,
        fehler=gelesen.fehler,
        signale=list(gelesen.signale),
        ohne_zuordnung=list(gelesen.ohne_zuordnung),
        einheiten=gelesen.einheiten,
        stammdaten=gelesen.stammdaten,
    )


def regelwerk(sitzung: Session) -> m.Regeln:
    """Die Regeln, wie sie jetzt gelten, und das Verzeichnis der Fachlogik."""
    gilt = sitzung.scalars(
        select(Regel).where(Regel.stand == "freigegeben").order_by(Regel.messprogramm, Regel.id)
    ).all()
    ausnahmen: dict[str, list[m.AusnahmeAus]] = {}
    for r in gilt:
        if r.pruefstand:
            a = ausnahme_aus(r.inhalt)
            ausnahmen.setdefault(r.messprogramm, []).append(
                m.AusnahmeAus(
                    pruefstand=r.pruefstand,
                    kanaele=_nach_signal(a.kanaele),
                    ohne=sorted(a.ohne),
                    feste_einheiten=a.feste_einheiten,
                    herkunft=_herkunft(r),
                )
            )
    return m.Regeln(
        messprogramme=[
            m.Messprogramm(
                name=p.name,
                gruppe=p.gruppe,
                einheit_steht_in=p.einheit,
                kanaele=[
                    m.Zuordnung(
                        kanal=kanal,
                        signal=signal,
                        pflicht=kanal in p.pflicht,
                        feste_einheit=p.feste_einheiten.get(kanal),
                    )
                    for kanal, signal in _nach_signal(p.kanaele).items()
                ],
                ohne=sorted(p.ohne),
                stammdaten=_nach_stammdaten(p.stammdaten),
                herkunft=_herkunft(r),
                ausnahmen=sorted(ausnahmen.get(p.name, []), key=lambda a: a.pruefstand),
            )
            for r in gilt
            if not r.pruefstand
            for p in [programm_aus(r.messprogramm, r.inhalt)]
        ],
        vorschlaege=[
            regel_fassung(r)
            for r in sitzung.scalars(
                select(Regel)
                .where(Regel.stand == "vorschlag")
                .order_by(Regel.messprogramm, Regel.pruefstand, Regel.id)
            )
        ],
        ohne_zuordnung=[
            m.OhneZuordnung(
                messprogramm=f.messprogramm,
                gruppe=f.gruppe,
                kanal=f.kanal,
                pruefstaende=f.pruefstaende,
                dateien=f.dateien,
                kanaele=f.kanaele,
            )
            for f in ohne_zuordnung(sitzung)
        ],
        zuordenbar=list(regeln.SIGNALE),
        stammdaten=list(regeln.STAMMDATEN),
        signale=[
            m.SignalAus(
                signal=k.signal,
                messgroesse=k.messgroesse,
                einheit=k.einheit,
                rolle=k.rolle,
                art=k.art,
            )
            for k in KANAELE
        ],
        umrechnungen=[
            m.Umrechnung(messgroesse=groesse, einheit=einheit, faktor=faktor, versatz=versatz)
            for groesse, einheiten in UMRECHNUNG.items()
            for einheit, (faktor, versatz) in einheiten.items()
        ],
        klassierungen=[
            m.Klassierung(
                messgroesse=k.messgroesse,
                einheit=k.einheit,
                fassung=k.fassung,
                klassenbreite=k.klassenbreite,
                groesster_betrag=k.groesster_betrag,
                hysterese=k.hysterese,
            )
            for k in KLASSIERUNGEN
        ],
    )
