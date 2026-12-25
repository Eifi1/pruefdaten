"""Messdateien, ihre Fassungen und ihr Weg."""

import posixpath
from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Datei,
    DimMessdatei,
    Ereignis,
    FaktKennwertDatei,
    Fassung,
    Pruefstand,
    Untersuchung,
    Versuch,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform import QUITTUNG, VORSCHAU
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.gemeinsam import anzahl_fassungen
from pruefdaten_schnittstelle.abfragen.messrechner import messrechner

FEHLGESCHLAGEN = "fehlgeschlagen"  # kein Status der Buchführung: eine Datei mit vermerktem Fehler


_groesse = (
    select(Fassung.groesse_byte)
    .where(Fassung.datei_id == Datei.id)
    .order_by(Fassung.nummer.desc())
    .limit(1)
    .scalar_subquery()
)


_DATEIZEILE = (
    select(
        Datei,
        Pruefstand.name.label("pruefstand"),
        Versuch.name.label("versuch"),
        anzahl_fassungen.label("fassungen"),
        _groesse.label("groesse_byte"),
    )
    .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
    .join(Versuch, Versuch.id == Datei.versuch_id, isouter=True)
)


def _wege(sitzung: Session, speicher: Speicher, dateien: Sequence[Datei]) -> dict[int, m.Weg]:
    """Je Datei, was ihr Weg braucht. Liest den Speicher nur unter dem gemeinsamen Vorsatz."""
    if not dateien:
        return {}
    ids = [d.id for d in dateien]
    gueltige: dict[int, Fassung] = {}
    for fassung_ in sitzung.scalars(
        select(Fassung).where(Fassung.datei_id.in_(ids)).order_by(Fassung.nummer)
    ):
        gueltige[fassung_.datei_id] = fassung_  # die höchste Nummer bleibt
    rechnungen: dict[int, list[Any]] = {}
    for r in sitzung.execute(
        select(
            DimMessdatei.buch_id,
            FaktKennwertDatei.fassung,
            FaktKennwertDatei.version,
            FaktKennwertDatei.berechnet_am,
            Vorschrift.freigegeben_am,
            Vorschrift.freigegeben_von,
        )
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .join(Vorschrift, Vorschrift.version == FaktKennwertDatei.version)
        .where(DimMessdatei.buch_id.in_(ids))
    ):
        rechnungen.setdefault(r.buch_id, []).append(r)
    juengster: dict[int, Untersuchung] = {}
    for einer in sitzung.scalars(
        select(Untersuchung).where(Untersuchung.datei_id.in_(ids)).order_by(Untersuchung.id)
    ):
        if (f := gueltige.get(einer.datei_id)) and einer.fassung == f.nummer:
            juengster[einer.datei_id] = einer
    ordner = posixpath.commonpath([f"{QUITTUNG}/{d.schluessel}" for d in dateien])
    quittungen = speicher.bestand(f"{ordner}/")
    rechner = {r.pruefstand: r for r in messrechner(sitzung, speicher)}
    # .all(): dict() nähme das Ergebnis sonst als Zuordnung und scheiterte
    namen = dict(sitzung.execute(select(Pruefstand.id, Pruefstand.name)).all())

    wege = {}
    for d in dateien:
        f = gueltige.get(d.id)
        mr = rechner.get(namen.get(d.pruefstand_id, ""))
        quittung = quittungen.get(f"{QUITTUNG}/{d.schluessel}/{f.sha256}.json") if f else None
        passend = [r for r in rechnungen.get(d.id, []) if f and r.fassung == f.nummer]
        juengste = max(passend, key=lambda r: r.berechnet_am, default=None)
        # Wie _waehle: Sichtbar ist die zuletzt freigegebene Version der gültigen Fassung
        frei = max(
            (r for r in passend if r.freigegeben_am is not None),
            key=lambda r: (r.freigegeben_am, r.berechnet_am),
            default=None,
        )
        lauf = juengster.get(d.id)
        wege[d.id] = m.Weg(
            fertig_am=f.fertig_am if f else None,
            untersuchung=m.UntersuchungAus.model_validate(lauf, from_attributes=True)
            if lauf
            else None,
            quittiert_am=quittung.fassungen[0].geaendert
            if quittung and quittung.fassungen and not quittung.geloescht
            else None,
            gerechnet_am=juengste.berechnet_am if juengste else None,
            gerechnet_mit=juengste.version if juengste else None,
            sichtbar_seit=max(frei.freigegeben_am, frei.berechnet_am) if frei else None,
            freigegeben_mit=frei.version if frei else None,
            freigegeben_von=frei.freigegeben_von if frei else None,
            abgeholt_am=f.abgeholt_am if f else None,
            lokal_geloescht_am=f.lokal_geloescht_am if f else None,
            lokal_geloescht_grund=f.lokal_geloescht_grund if f else None,
            letzter_kontakt=mr.letzter_kontakt if mr else None,
            aufbewahrung_tage=mr.aufbewahrung_tage if mr else None,
        )
    return wege


def _dateizeile(zeile: Any, weg: m.Weg) -> dict[str, Any]:
    d: Datei = zeile.Datei
    return {
        "id": d.id,
        "schluessel": d.schluessel,
        "name": d.schluessel.rsplit("/", 1)[-1],
        "pruefstand": zeile.pruefstand,
        "versuch_id": d.versuch_id,
        "versuch": zeile.versuch,
        "lastzyklus": d.lastzyklus,
        "startzeit": d.startzeit,
        "status": d.status,
        "quarantaene_grund": d.quarantaene_grund,
        "fehler": d.fehler,
        "geloescht": d.deleted,
        "eingegangen_am": d.eingegangen_am,
        "fassungen": zeile.fassungen,
        "groesse_byte": zeile.groesse_byte or 0,
        "weg": weg,
    }


def dateien(
    sitzung: Session,
    speicher: Speicher,
    *,
    status: Sequence[str] = (),
    pruefstand: Sequence[str] = (),
    versuch_id: int | None,
    suche: str | None,
    seite: int,
    je_seite: int,
) -> m.Dateiliste:
    """Mehrere Werte eines Filters gelten mit «oder», verschiedene Filter mit «und»."""
    bedingungen: list[ColumnElement[bool]] = []
    je_status: list[ColumnElement[bool]] = []
    for einer in status:
        if einer == FEHLGESCHLAGEN:
            je_status.append(and_(Datei.fehler.is_not(None), ~Datei.deleted))
        elif einer == "geloescht":
            je_status.append(Datei.deleted.is_(True))
        else:
            je_status.append(Datei.status == einer)
    if je_status:
        bedingungen.append(or_(*je_status))
    if pruefstand:
        bedingungen.append(Pruefstand.name.in_(pruefstand))
    if versuch_id is not None:
        bedingungen.append(Datei.versuch_id == versuch_id)
    if suche:
        bedingungen.append(Datei.schluessel.icontains(suche, autoescape=True))
    gesamt = sitzung.scalars(
        select(func.count())
        .select_from(Datei)
        .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
        .where(*bedingungen)
    ).one()
    zeilen = sitzung.execute(
        _DATEIZEILE.where(*bedingungen)
        .order_by(Datei.eingegangen_am.desc(), Datei.id.desc())
        .limit(je_seite)
        .offset((seite - 1) * je_seite)
    ).all()
    wege = _wege(sitzung, speicher, [z.Datei for z in zeilen])
    return m.Dateiliste(
        gesamt=gesamt, zeilen=[m.Dateizeile(**_dateizeile(z, wege[z.Datei.id])) for z in zeilen]
    )


def datei(sitzung: Session, speicher: Speicher, datei_id: int) -> m.Dateidetail | None:
    zeile = sitzung.execute(_DATEIZEILE.where(Datei.id == datei_id)).one_or_none()
    if zeile is None:
        return None
    d: Datei = zeile.Datei
    versuch = sitzung.get(Versuch, d.versuch_id) if d.versuch_id is not None else None
    fassungen = list(
        sitzung.scalars(select(Fassung).where(Fassung.datei_id == d.id).order_by(Fassung.nummer))
    )
    gerechnet: dict[int, list[str]] = {}
    for fassung, version in sitzung.execute(
        select(FaktKennwertDatei.fassung, FaktKennwertDatei.version)
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .where(DimMessdatei.buch_id == d.id)
        .order_by(FaktKennwertDatei.version)
    ):
        gerechnet.setdefault(fassung, []).append(version)
    quittungen = speicher.schluessel(f"{QUITTUNG}/{d.schluessel}/")
    vorschauen = speicher.schluessel(f"{VORSCHAU}/{d.schluessel}/")
    im_speicher = speicher.bestand(d.schluessel).get(d.schluessel)
    hochgeladen = {o.kennung: o.geaendert for o in im_speicher.fassungen} if im_speicher else {}
    hoechste = max((f.nummer for f in fassungen), default=0)
    return m.Dateidetail(
        **_dateizeile(zeile, _wege(sitzung, speicher, [d])[d.id]),
        messprogramm=sitzung.get_one(Pruefstand, d.pruefstand_id).messprogramm,
        fehler_am=d.fehler_am,
        fehlversuche=d.fehlversuche,
        geloescht_am=d.deleted_at,
        zurueckholbar=d.deleted and bool(im_speicher and im_speicher.fassungen),
        versuch_daten=m.VersuchKurz.model_validate(versuch, from_attributes=True)
        if versuch
        else None,
        fassungen_liste=[
            m.FassungAus(
                nummer=f.nummer,
                sha256=f.sha256,
                groesse_byte=f.groesse_byte,
                eingegangen_am=f.eingegangen_am,
                fertig_am=f.fertig_am,
                hochgeladen_am=hochgeladen.get(f.speicher_fassung),
                speicher_fassung=f.speicher_fassung,
                gueltig=f.nummer == hoechste,
                quittiert=f"{QUITTUNG}/{d.schluessel}/{f.sha256}.json" in quittungen,
                abgeholt_am=f.abgeholt_am,
                lokal_geloescht_am=f.lokal_geloescht_am,
                vorschau=f"{VORSCHAU}/{d.schluessel}/{f.nummer}.json" in vorschauen,
                versionen=gerechnet.get(f.nummer, []),
            )
            for f in fassungen
        ],
        ereignisse=[
            m.EreignisAus.model_validate(e, from_attributes=True)
            for e in sitzung.scalars(
                select(Ereignis).where(Ereignis.datei_id == d.id).order_by(Ereignis.id)
            )
        ],
        untersuchungen=[
            m.UntersuchungAus.model_validate(u, from_attributes=True)
            for u in sitzung.scalars(
                select(Untersuchung).where(Untersuchung.datei_id == d.id).order_by(Untersuchung.id)
            )
        ],
    )


def fassung(sitzung: Session, datei_id: int, nummer: int | None) -> tuple[Datei, Fassung] | None:
    """Die Datei mit der verlangten Fassung, ohne Angabe mit der gültigen."""
    abfrage = select(Datei, Fassung).join(Fassung, Fassung.datei_id == Datei.id)
    abfrage = abfrage.where(Datei.id == datei_id)
    if nummer is not None:
        abfrage = abfrage.where(Fassung.nummer == nummer)
    zeile = sitzung.execute(abfrage.order_by(Fassung.nummer.desc()).limit(1)).one_or_none()
    return (zeile[0], zeile[1]) if zeile else None
