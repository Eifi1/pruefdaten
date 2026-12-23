"""Liest Buchführung und Kennwerte für die Schnittstelle. Hier wird nichts geändert."""

import json
import posixpath
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, and_, func, or_, select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    DimKanal,
    DimKennwertart,
    DimKlasse,
    DimMessdatei,
    DimRegelkreis,
    Ereignis,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    FaktRegelguete,
    Fassung,
    Pruefbericht,
    Pruefstand,
    Regel,
    Untersuchung,
    Vergleich,
    Versuch,
    VersuchAenderung,
    Weitergabe,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.herkunft import fingerabdruck, stellen
from pruefdaten_fachlogik.herkunft import quelltext as herkunft_quelltext
from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KENNWERTNAMEN,
    KLASSIERUNGEN,
    NACH_SIGNAL,
    REGELKREISE,
)
from pruefdaten_plattform import (
    LEBENSZEICHEN,
    MELDUNGEN,
    QUITTUNG,
    VORSCHAU,
    regeln,
    schluessel_entscheid,
)
from pruefdaten_plattform.einheiten import UMRECHNUNG
from pruefdaten_plattform.pruefbericht.ablage import (
    Reihe,
    laeufe_des_vergleichs,
    lage_des_vergleichs,
    reihe_von,
)
from pruefdaten_plattform.pruefbericht.daten import bereiche, grundlagen
from pruefdaten_plattform.pruefbericht.laufvergleich import VORLAGE as VORLAGE_VERGLEICH
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_plattform.pruefbericht.laufvergleich import stand_des_pruefberichts
from pruefdaten_plattform.pruefbericht.setzen import VORLAGE
from pruefdaten_plattform.pruefbericht.weitergabe import ausstehende
from pruefdaten_plattform.regelpflege import ohne_zuordnung
from pruefdaten_plattform.regelwerk import ausnahme_aus, programm_aus
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.profillauf import GRENZEN, profillaeufe

FEHLGESCHLAGEN = "fehlgeschlagen"  # kein Status der Buchführung: eine Datei mit vermerktem Fehler

_fassungen = select(func.count()).where(Fassung.datei_id == Datei.id).scalar_subquery()
# Die Nummer der gültigen Fassung einer Datei, für Abfragen über Fassungen
_hoechste = (
    select(func.max(Fassung.nummer))
    .where(Fassung.datei_id == Datei.id)
    .correlate(Datei)
    .scalar_subquery()
)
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
        _fassungen.label("fassungen"),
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


# --- Kennwerte einer Datei ---------------------------------------------------------------


def _gerechnet(sitzung: Session, datei_id: int) -> list[Any]:
    """Alle Fassungen und Versionen mit Kennwerten, die zuletzt freigegebene Version zuerst."""
    return list(
        sitzung.execute(
            select(
                FaktKennwertDatei.messdatei_key,
                FaktKennwertDatei.fassung,
                FaktKennwertDatei.version,
                FaktKennwertDatei.berechnet_am,
                Vorschrift.freigegeben_am,
                DimMessdatei.gueltige_fassung,
            )
            .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
            .join(Vorschrift, Vorschrift.version == FaktKennwertDatei.version)
            .where(DimMessdatei.buch_id == datei_id)
            .order_by(
                FaktKennwertDatei.fassung.desc(),
                Vorschrift.freigegeben_am.desc().nulls_last(),
                FaktKennwertDatei.berechnet_am.desc(),
            )
        ).all()
    )


def _waehle(sitzung: Session, datei_id: int, nummer: int | None, version: str | None) -> Any:
    """Die verlangte Rechnung. Ohne Angaben: gültige Fassung, zuletzt freigegebene Version.

    Dazu, ob das die Werte sind, die das Labor sieht, und die Liste aller Rechnungen.
    """
    alle = _gerechnet(sitzung, datei_id)
    if not alle:
        return None, False, alle
    gueltig = alle[0].gueltige_fassung
    nummer = gueltig if nummer is None else nummer
    passend = [g for g in alle if g.fassung == nummer]
    gewaehlt = next((g for g in passend if version in (None, g.version)), None)
    if gewaehlt is None:
        return None, False, alle
    sichtbar = (
        gewaehlt.fassung == gueltig
        and gewaehlt.freigegeben_am is not None
        and gewaehlt.version == passend[0].version
    )
    return gewaehlt, sichtbar, alle


def kennwerte(
    sitzung: Session, datei_id: int, nummer: int | None, version: str | None
) -> m.KennwerteAus | None:
    gefunden = fassung(sitzung, datei_id, nummer)
    gewaehlt, sichtbar, alle = _waehle(sitzung, datei_id, nummer, version)
    if gefunden is None or gewaehlt is None:
        return None
    datei_, fassung_ = gefunden
    wo = {
        "messdatei_key": gewaehlt.messdatei_key,
        "fassung": gewaehlt.fassung,
        "version": gewaehlt.version,
    }
    zusatz: dict[int, dict[str, m.Zusatzwert]] = {}
    for z, art, einheit_kanal in sitzung.execute(
        select(FaktKennwertZusatz, DimKennwertart, DimKanal.einheit)
        .join(DimKennwertart, DimKennwertart.kennwertart_key == FaktKennwertZusatz.kennwertart_key)
        .join(DimKanal, DimKanal.kanal_key == FaktKennwertZusatz.kanal_key)
        .filter_by(**wo)
    ):
        zusatz.setdefault(z.kanal_key, {})[art.name] = m.Zusatzwert(
            wert=z.wert, einheit=art.einheit or einheit_kanal
        )
    reihenfolge = {k.signal: i for i, k in enumerate(KANAELE)}
    kanaele = [
        m.Kanalkennwerte(
            signal=k.signal,
            messgroesse=k.messgroesse,
            einheit=k.einheit,
            art=k.art,
            minimum=f.minimum,
            maximum=f.maximum,
            mittelwert=f.mittelwert,
            anzahl_werte=f.anzahl_werte,
            zusatz=zusatz.get(k.kanal_key, {}),
        )
        for f, k in sitzung.execute(
            select(FaktKennwertKanal, DimKanal)
            .join(DimKanal, DimKanal.kanal_key == FaktKennwertKanal.kanal_key)
            .filter_by(**wo)
        )
    ]
    kanaele.sort(key=lambda k: reihenfolge.get(k.signal, len(reihenfolge)))
    je_datei = sitzung.scalars(select(FaktKennwertDatei).filter_by(**wo)).one()
    return m.KennwerteAus(
        herkunft=m.Herkunft(
            datei_id=datei_.id,
            schluessel=datei_.schluessel,
            fassung=fassung_.nummer,
            sha256=fassung_.sha256,
            version=gewaehlt.version,
            freigegeben_am=gewaehlt.freigegeben_am,
            berechnet_am=gewaehlt.berechnet_am,
            sichtbar=sichtbar,
        ),
        datei=m.Dateikennwerte.model_validate(je_datei, from_attributes=True),
        kanaele=kanaele,
        regelguete=[
            m.RegelgueteAus(
                regelkreis=r.name,
                einheit=r.einheit,
                mae=f.mae,
                rmse=f.rmse,
                groesste_abweichung=f.groesste_abweichung,
                r2=f.r2,
                anzahl_werte=f.anzahl_werte,
            )
            for f, r in sitzung.execute(
                select(FaktRegelguete, DimRegelkreis)
                .join(DimRegelkreis, DimRegelkreis.regelkreis_key == FaktRegelguete.regelkreis_key)
                .filter_by(**wo)
            )
        ],
        gerechnet=[
            m.Gerechnet(
                fassung=g.fassung, version=g.version, freigegeben=g.freigegeben_am is not None
            )
            for g in alle
        ],
    )


def _klassen(sitzung: Session, messgroesse: str, grenzen_fassung: int) -> list[m.Klasse]:
    return [
        m.Klasse.model_validate(k, from_attributes=True)
        for k in sitzung.scalars(
            select(DimKlasse)
            .where(
                DimKlasse.messgroesse == messgroesse, DimKlasse.grenzen_fassung == grenzen_fassung
            )
            .order_by(DimKlasse.nummer)
        )
    ]


def _kollektiv(
    sitzung: Session,
    signal: str,
    zellen: Sequence[Any],
    grenzen_fassung: int | None,
    messdateien: int,
) -> m.KollektivAus | None:
    kanal = sitzung.scalars(select(DimKanal).where(DimKanal.signal == signal)).one_or_none()
    if kanal is None:
        return None
    return m.KollektivAus(
        signal=signal,
        einheit=kanal.einheit,
        grenzen_fassung=grenzen_fassung,
        klassen=_klassen(sitzung, kanal.messgroesse, grenzen_fassung) if grenzen_fassung else [],
        zellen=[m.Zelle(von=z.von, nach=z.nach, anzahl=z.anzahl) for z in zellen],
        summe=sum(z.anzahl for z in zellen),
        messdateien=messdateien,
    )


def kollektiv_der_datei(
    sitzung: Session, datei_id: int, signal: str, nummer: int | None, version: str | None
) -> m.KollektivAus | None:
    gewaehlt, _, _ = _waehle(sitzung, datei_id, nummer, version)
    if gewaehlt is None:
        return None
    von, nach = DimKlasse.__table__.alias("von"), DimKlasse.__table__.alias("nach")
    zellen = sitzung.execute(
        select(
            von.c.nummer.label("von"),
            nach.c.nummer.label("nach"),
            FaktKollektiv.anzahl_schwingspiele.label("anzahl"),
            von.c.grenzen_fassung,
        )
        .join(von, von.c.klasse_key == FaktKollektiv.klasse_von_key)
        .join(nach, nach.c.klasse_key == FaktKollektiv.klasse_nach_key)
        .join(DimKanal, DimKanal.kanal_key == FaktKollektiv.kanal_key)
        .where(
            FaktKollektiv.messdatei_key == gewaehlt.messdatei_key,
            FaktKollektiv.fassung == gewaehlt.fassung,
            FaktKollektiv.version == gewaehlt.version,
            DimKanal.signal == signal,
        )
        .order_by(von.c.nummer, nach.c.nummer)
    ).all()
    return _kollektiv(sitzung, signal, zellen, zellen[0].grenzen_fassung if zellen else None, 1)


def kollektiv_des_versuchs(sitzung: Session, versuch_id: int, signal: str) -> m.KollektivAus | None:
    """Die Kollektive aller Lastzyklen zusammengezählt, wie das Labor sie sieht.

    Zusammengezählt wird nur innerhalb einer Fassung der Klassengrenzen, hier der neuesten.
    """
    zellen = sitzung.execute(
        text(
            "SELECT klasse_von AS von, klasse_nach AS nach, "
            "sum(anzahl_schwingspiele)::bigint AS anzahl, grenzen_fassung, "
            "count(DISTINCT datei_id) AS messdateien "
            "FROM kennwerte.sicht_kollektiv "
            "WHERE versuch_id = :versuch AND signal = :signal AND grenzen_fassung = ("
            "  SELECT max(grenzen_fassung) FROM kennwerte.sicht_kollektiv "
            "  WHERE versuch_id = :versuch AND signal = :signal) "
            "GROUP BY klasse_von, klasse_nach, grenzen_fassung ORDER BY 1, 2"
        ),
        {"versuch": versuch_id, "signal": signal},
    ).all()
    messdateien = sitzung.execute(
        text(
            "SELECT count(DISTINCT datei_id) FROM kennwerte.sicht_kollektiv "
            "WHERE versuch_id = :versuch AND signal = :signal"
        ),
        {"versuch": versuch_id, "signal": signal},
    ).scalar_one()
    return _kollektiv(
        sitzung, signal, zellen, zellen[0].grenzen_fassung if zellen else None, messdateien
    )


# --- Versuche ----------------------------------------------------------------------------


def versuche(sitzung: Session, versuch_id: int | None = None) -> list[m.VersuchZeile]:
    abfrage = (
        select(
            Versuch,
            Pruefstand.name.label("pruefstand"),
            Pruefstand.messprogramm,
            func.count(Datei.id).label("dateien"),
            func.count(Datei.id).filter(Datei.status == "geprueft").label("geprueft"),
            func.count(Datei.id).filter(Datei.status == "quarantaene").label("quarantaene"),
            func.min(Datei.startzeit).label("erster_start"),
            func.max(Datei.startzeit).label("letzter_start"),
        )
        .join(Pruefstand, Pruefstand.id == Versuch.pruefstand_id)
        .join(Datei, Datei.versuch_id == Versuch.id, isouter=True)
        .group_by(Versuch.id, Pruefstand.name, Pruefstand.messprogramm)
        .order_by(Pruefstand.name, Versuch.name)
    )
    if versuch_id is not None:
        abfrage = abfrage.where(Versuch.id == versuch_id)
    mit_kennwerten = set(
        sitzung.scalars(
            text(
                "SELECT DISTINCT versuch_id FROM kennwerte.sicht_messdatei "
                "WHERE lastzyklus IS NOT NULL"
            )
        )
    )
    return [
        m.VersuchZeile(
            id=z.Versuch.id,
            name=z.Versuch.name,
            auftrag=z.Versuch.auftrag,
            projekt=z.Versuch.projekt,
            pruefling=z.Versuch.pruefling,
            lastzyklen_geplant=z.Versuch.lastzyklen_geplant,
            pruefstand=z.pruefstand,
            messprogramm=z.messprogramm,
            dateien=z.dateien,
            geprueft=z.geprueft,
            quarantaene=z.quarantaene,
            erster_start=z.erster_start,
            letzter_start=z.letzter_start,
            vergleichbar=z.Versuch.id in mit_kennwerten,
        )
        for z in sitzung.execute(abfrage)
    ]


_JE_DATEI = [
    ("steifigkeit_n_je_mm", "Steifigkeit", "N/mm"),
    ("arbeit_j", "Arbeit", "J"),
    ("anzahl_schwingspiele", "Anzahl Schwingspiele", ""),
    ("dauer_s", "Dauer", "s"),
]
_REGELGUETE = [
    ("rmse", "RMSE"),
    ("mae", "Mittlere Abweichung"),
    ("groesste_abweichung", "Grösste Abweichung"),
    ("r2", "R²"),
]


def _signalname(signal: str) -> str:
    """Der Name eines Signals für Menschen, etwa «Kraft Soll» für kraft_soll."""
    kanal = NACH_SIGNAL.get(signal)
    return kanal.bezeichnung if kanal else signal


def _regelkreisname(name: str) -> str:
    """«Regelgüte Kraft» für den Regelkreis kraft: benannt nach der Messgrösse."""
    kreis = next((r for r in REGELKREISE if r.name == name), None)
    kanal = NACH_SIGNAL.get(kreis.ist_signal) if kreis else None
    return f"Regelgüte {kanal.messgroesse if kanal else name}"


def verlauf(sitzung: Session, versuch_id: int) -> m.Verlauf | None:
    """Die Kennwerte aller Lastzyklen eines Versuchs, wie das Labor sie sieht."""
    gefunden = versuche(sitzung, versuch_id)
    if not gefunden:
        return None
    wo = {"versuch": versuch_id}
    punkte: dict[int, m.Verlaufspunkt] = {}
    groessen: dict[str, m.Groesse] = {}

    for z in sitzung.execute(
        text("SELECT * FROM kennwerte.sicht_messdatei WHERE versuch_id = :versuch"), wo
    ):
        punkte[z.datei_id] = m.Verlaufspunkt(
            datei_id=z.datei_id,
            lastzyklus=z.lastzyklus,
            startzeit=z.startzeit,
            fassung=z.fassung,
            version=z.version,
            werte={f"datei.{spalte}": getattr(z, spalte) for spalte, _, _ in _JE_DATEI},
        )
    for spalte, bezeichnung, einheit in _JE_DATEI:
        groessen[f"datei.{spalte}"] = m.Groesse(
            schluessel=f"datei.{spalte}",
            gruppe="Messdatei",
            bezeichnung=bezeichnung,
            einheit=einheit,
        )
    for z in sitzung.execute(
        text("SELECT * FROM kennwerte.sicht_kennwerte WHERE versuch_id = :versuch"), wo
    ):
        schluessel = f"{z.signal}.{z.kennwert}"
        groessen.setdefault(
            schluessel,
            m.Groesse(
                schluessel=schluessel,
                gruppe=_signalname(z.signal),
                bezeichnung=KENNWERTNAMEN.get(z.kennwert, z.kennwert),
                einheit=z.einheit,
            ),
        )
        if z.datei_id in punkte:
            punkte[z.datei_id].werte[schluessel] = z.wert
    for z in sitzung.execute(
        text("SELECT * FROM kennwerte.sicht_regelguete WHERE versuch_id = :versuch"), wo
    ):
        for spalte, bezeichnung in _REGELGUETE:
            schluessel = f"regelguete.{z.regelkreis}.{spalte}"
            groessen.setdefault(
                schluessel,
                m.Groesse(
                    schluessel=schluessel,
                    gruppe=_regelkreisname(z.regelkreis),
                    bezeichnung=bezeichnung,
                    einheit="" if spalte == "r2" else z.einheit,
                ),
            )
            if z.datei_id in punkte:
                punkte[z.datei_id].werte[schluessel] = getattr(z, spalte)
    return m.Verlauf(
        versuch=gefunden[0],
        groessen=list(groessen.values()),
        punkte=sorted(punkte.values(), key=lambda p: (p.lastzyklus or 0, p.datei_id)),
    )


# --- Prüfberichte ------------------------------------------------------------------------


Berichtsstand = Literal["entwurf", "freigegeben", "ueberholt"]


def _stand(b: Pruefbericht, juengste: Pruefbericht, heute: str) -> Berichtsstand:
    if b.freigegeben_am is not None:
        return "freigegeben"
    return "entwurf" if b is juengste and b.grundlage == heute else "ueberholt"


def _fassungen_der_reihe(sitzung: Session, reihe: Reihe) -> Sequence[Pruefbericht]:
    return sitzung.scalars(
        select(Pruefbericht).where(reihe.gehoert_dazu).order_by(Pruefbericht.nummer.desc())
    ).all()


def pruefberichte(sitzung: Session, reihe: Reihe) -> m.Pruefberichte | None:
    """Alle Fassungen einer Reihe, und ob eine neue etwas brächte."""
    if reihe.art == "versuch":
        grundlage = grundlagen(sitzung, reihe.id).get(reihe.id)
        if grundlage is None:
            return None
        heute, fertig, vorlage = grundlage.pruefsumme, grundlage.fertig, VORLAGE
        fehlend = bereiche(grundlage.fehlend)
        hindernis = None if grundlage.nummern else "Es gibt noch keine freigegebenen Kennwerte"
    else:
        laeufe = laeufe_des_vergleichs(sitzung, reihe.id)
        if not laeufe:
            return None
        lage = lage_des_vergleichs(sitzung, laeufe)
        heute, fertig, vorlage = lage.grundlage, lage.fertig, VORLAGE_VERGLEICH
        fehlend, hindernis = "", lage.hindernis
    eintraege = _fassungen_der_reihe(sitzung, reihe)
    weitergaben: dict[int, list[m.WeitergabeAus]] = {b.id: [] for b in eintraege}
    for w in sitzung.scalars(
        select(Weitergabe)
        .where(Weitergabe.pruefbericht_id.in_(weitergaben))
        .order_by(Weitergabe.am, Weitergabe.id)
    ):
        weitergaben[w.pruefbericht_id].append(
            m.WeitergabeAus.model_validate(w, from_attributes=True)
        )
    juengste = eintraege[0] if eintraege else None
    return m.Pruefberichte(
        berichte=[
            m.PruefberichtAus(
                id=b.id,
                nummer=b.nummer,
                stand=_stand(b, eintraege[0], heute),
                aktuell=b.grundlage == heute,
                vorlage=b.vorlage,
                erstellt_am=b.erstellt_am,
                erstellt_von=b.erstellt_von,
                freigegeben_am=b.freigegeben_am,
                freigegeben_von=b.freigegeben_von,
                freigegeben_kennung=b.freigegeben_kennung,
                freigegeben_rolle=b.freigegeben_rolle,
                bemerkung=b.bemerkung,
                sha256=b.sha256,
                weitergaben=weitergaben[b.id],
            )
            for b in eintraege
        ],
        hindernis=hindernis,
        neu_sinnvoll=juengste is None or (juengste.grundlage, juengste.vorlage) != (heute, vorlage),
        fertig=fertig,
        fehlend=fehlend,
        ausstehend=[
            m.AusstehendAus(empfaenger=a.empfaenger, hat=a.hat, gilt=a.gilt.nummer)
            for a in ausstehende(sitzung)
            if reihe_von(a.gilt) == reihe
        ],
    )


def pruefbericht(sitzung: Session, bericht_id: int) -> tuple[Pruefbericht, str] | None:
    """Der Eintrag und wie sein PDF heisst, ohne Fassung und Endung."""
    bericht = sitzung.get(Pruefbericht, bericht_id)
    if bericht is None:
        return None
    if bericht.versuch_id is not None:
        return bericht, f"pruefbericht-{sitzung.get_one(Versuch, bericht.versuch_id).name}"
    nummer = sitzung.get_one(Vergleich, bericht.vergleich_id).nummer
    return bericht, f"vergleichsbericht-{kennung_des_vergleichs(nummer)}"


def _laeufe(sitzung: Session, versuch_ids: Sequence[int]) -> list[m.VergleichslaufAus]:
    laeufe = []
    for versuch_id in versuch_ids:
        g = grundlagen(sitzung, versuch_id)[versuch_id]
        stand = stand_des_pruefberichts(sitzung, versuch_id, g.pruefsumme)
        laeufe.append(
            m.VergleichslaufAus(
                versuch_id=versuch_id,
                name=str(g.stammdaten["versuch"]),
                pruefstand=str(g.stammdaten["pruefstand"]),
                pruefbericht=stand.text,
                freigegeben=stand.freigegeben,
            )
        )
    return laeufe


def vergleiche(sitzung: Session, vergleich_id: int | None = None) -> list[m.VergleichAus]:
    """Die abgelegten Vergleiche, der jüngste zuerst."""
    abfrage = select(Vergleich).order_by(Vergleich.nummer.desc())
    if vergleich_id is not None:
        abfrage = abfrage.where(Vergleich.id == vergleich_id)
    ergebnis = []
    for v in sitzung.scalars(abfrage):
        versuch_ids = laeufe_des_vergleichs(sitzung, v.id)
        heute = lage_des_vergleichs(sitzung, versuch_ids).grundlage
        juengste = _fassungen_der_reihe(sitzung, Reihe("vergleich", v.id))[0]
        ergebnis.append(
            m.VergleichAus(
                id=v.id,
                kennung=kennung_des_vergleichs(v.nummer),
                laeufe=_laeufe(sitzung, versuch_ids),
                angelegt_am=v.angelegt_am,
                angelegt_von=v.angelegt_von,
                fassung=juengste.nummer,
                stand=_stand(juengste, juengste, heute),
                aktuell=juengste.grundlage == heute,
            )
        )
    return ergebnis


def _offene_entwuerfe(sitzung: Session) -> list[tuple[Pruefbericht, str]]:
    """Jüngste Fassungen zu Dauerläufen, die noch niemand freigegeben hat."""
    juengste = (
        select(func.max(Pruefbericht.nummer))
        .where(Pruefbericht.versuch_id == Versuch.id)
        .correlate(Versuch)
        .scalar_subquery()
    )
    return [
        (z[0], z[1])
        for z in sitzung.execute(
            select(Pruefbericht, Versuch.name)
            .join(Versuch, Versuch.id == Pruefbericht.versuch_id)
            .where(Pruefbericht.freigegeben_am.is_(None), Pruefbericht.nummer == juengste)
            .order_by(Pruefbericht.erstellt_am.desc())
            .limit(50)
        )
    ]


def _meldungen_zu_berichten(sitzung: Session) -> list[m.Meldung]:
    """Was freizugeben ist, und welchem Kunden eine neue Fassung fehlt."""
    meldungen = [
        m.Meldung(
            art="pruefbericht",
            zustaendig="fachverantwortung",
            text=f"{versuch}: Prüfbericht, Fassung {b.nummer} wartet auf die Freigabe",
            verweis=f"/versuche/{b.versuch_id}",
            seit=b.erstellt_am,
        )
        for b, versuch in _offene_entwuerfe(sitzung)
    ]
    for v in sitzung.scalars(select(Vergleich).order_by(Vergleich.nummer.desc())):
        lage = lage_des_vergleichs(sitzung, laeufe_des_vergleichs(sitzung, v.id))
        fassungen = _fassungen_der_reihe(sitzung, Reihe("vergleich", v.id))
        juengste, name = fassungen[0], kennung_des_vergleichs(v.nummer)
        if juengste.freigegeben_am is None and juengste.grundlage == lage.grundlage:
            meldungen.append(
                m.Meldung(
                    art="vergleichsbericht",
                    zustaendig="fachverantwortung",
                    text=f"{name}: Vergleichsbericht, Fassung {juengste.nummer} wartet auf die "
                    "Freigabe",
                    verweis=f"/vergleiche/{v.id}",
                    seit=juengste.erstellt_am,
                )
            )
        # Eine neue Fassung entsteht hier nie von selbst. Gemeldet wird das erst, wenn sie
        # sich erstellen lässt und jemand auf sie wartet
        elif juengste.grundlage != lage.grundlage and lage.fertig and lage.hindernis is None:
            wartet = sitzung.scalar(
                select(func.count())
                .select_from(Weitergabe)
                .where(Weitergabe.pruefbericht_id.in_([b.id for b in fassungen]))
            )
            if wartet:
                meldungen.append(
                    m.Meldung(
                        art="vergleich_ueberholt",
                        zustaendig="pruefen",
                        text=f"{name} ging an Kunden und ist überholt, eine neue Fassung fehlt",
                        verweis=f"/vergleiche/{v.id}",
                        seit=None,
                    )
                )
    for a in ausstehende(sitzung):
        _, name = pruefbericht(sitzung, a.gilt.id) or (None, "")
        hat = f"hat Fassung {a.hat}" if a.hat else "hat keine Fassung"
        meldungen.append(
            m.Meldung(
                art="weitergabe",
                zustaendig="pruefen",
                text=f"{name.partition('-')[2]}: {a.empfaenger} {hat}, gültig ist "
                f"Fassung {a.gilt.nummer}",
                verweis=f"/versuche/{a.gilt.versuch_id}"
                if a.gilt.versuch_id
                else f"/vergleiche/{a.gilt.vergleich_id}",
                seit=a.gilt.freigegeben_am,
            )
        )
    return meldungen


# --- Eigene Handlungen -------------------------------------------------------------------

HANDLUNGEN = 50


def handlungen(sitzung: Session, kennung: str) -> list[m.Handlung]:
    """Was unter einer Kennung festgehalten ist, über alle Tabellen, das Jüngste zuerst."""
    gefunden: list[m.Handlung] = []

    def lies[*T](
        was: Select[*T],
        von: Any,
        am: Any,
        text: Callable[[Any], str],
        verweis: Callable[[Any], str],
    ) -> None:
        """Eine Tabelle: von ist die Spalte der Kennung, am die Zeit dazu."""
        for zeile in sitzung.execute(
            was.where(von == kennung).order_by(am.desc()).limit(HANDLUNGEN)
        ).all():
            gefunden.append(
                m.Handlung(
                    zeit=zeile.zeit,
                    was=text(zeile),
                    verweis=verweis(zeile),
                    name=zeile.name,
                    rolle=getattr(zeile, "rolle", None),
                )
            )

    a, e, g, r, v, b, w = (
        VersuchAenderung,
        Ereignis,
        Abgleichslauf,
        Regel,
        Vergleich,
        Pruefbericht,
        Weitergabe,
    )
    lies(
        select(
            a.zeit, a.wer.label("name"), a.feld, a.versuch_id, Versuch.name.label("versuch")
        ).join(Versuch, Versuch.id == a.versuch_id),
        a.wer_kennung,
        a.zeit,
        lambda z: f"{z.versuch}: {z.feld} geändert",
        lambda z: f"/versuche/{z.versuch_id}",
    )
    lies(
        select(e.zeit, e.wer.label("name"), e.grund, e.datei_id, Datei.schluessel).join(
            Datei, Datei.id == e.datei_id
        ),
        e.wer_kennung,
        e.zeit,
        lambda z: f"{posixpath.basename(z.schluessel)}: {z.grund}",
        lambda z: f"/dateien/{z.datei_id}",
    )
    lies(
        select(g.zeit, g.wer.label("name")),
        g.wer_kennung,
        g.zeit,
        lambda _: "Abgleich ausgelöst",
        lambda _: "/",
    )
    regel = (r.messprogramm, r.pruefstand, r.fassung)

    def regelname(z: Any) -> str:
        an = f" an {z.pruefstand}" if z.pruefstand else ""
        return f"Regel {z.messprogramm}{an}, Fassung {z.fassung}"

    lies(
        select(r.vorgeschlagen_am.label("zeit"), r.vorgeschlagen_von.label("name"), *regel),
        r.vorgeschlagen_kennung,
        r.vorgeschlagen_am,
        lambda z: f"{regelname(z)} vorgeschlagen",
        lambda _: "/regeln",
    )
    lies(
        select(
            r.freigegeben_am.label("zeit"),
            r.freigegeben_von.label("name"),
            r.freigegeben_rolle.label("rolle"),
            *regel,
        ),
        r.freigegeben_kennung,
        r.freigegeben_am,
        lambda z: f"{regelname(z)} freigegeben",
        lambda _: "/regeln",
    )
    lies(
        select(v.angelegt_am.label("zeit"), v.angelegt_von.label("name"), v.id, v.nummer),
        v.angelegt_kennung,
        v.angelegt_am,
        lambda z: f"{kennung_des_vergleichs(z.nummer)} angelegt",
        lambda z: f"/vergleiche/{z.id}",
    )
    bericht = (
        b.nummer,
        b.versuch_id,
        b.vergleich_id,
        Versuch.name.label("versuch"),
        v.nummer.label("vb"),
    )

    def berichtsname(z: Any) -> str:
        wozu = z.versuch or kennung_des_vergleichs(z.vb)
        return f"{wozu}: Bericht, Fassung {z.nummer}"

    def zum_bericht(z: Any) -> str:
        return f"/versuche/{z.versuch_id}" if z.versuch_id else f"/vergleiche/{z.vergleich_id}"

    def berichte(*spalten: Any) -> Select[Any]:
        return (
            select(*spalten, *bericht)
            .select_from(b)
            .outerjoin(Versuch, Versuch.id == b.versuch_id)
            .outerjoin(v, v.id == b.vergleich_id)
        )

    lies(
        berichte(b.erstellt_am.label("zeit"), b.erstellt_von.label("name")),
        b.erstellt_kennung,
        b.erstellt_am,
        lambda z: f"{berichtsname(z)} erstellt",
        zum_bericht,
    )
    lies(
        berichte(
            b.freigegeben_am.label("zeit"),
            b.freigegeben_von.label("name"),
            b.freigegeben_rolle.label("rolle"),
        ),
        b.freigegeben_kennung,
        b.freigegeben_am,
        lambda z: f"{berichtsname(z)} freigegeben",
        zum_bericht,
    )
    lies(
        berichte(w.erfasst_am.label("zeit"), w.erfasst_von.label("name"), w.empfaenger).join(
            w, w.pruefbericht_id == b.id
        ),
        w.erfasst_kennung,
        w.erfasst_am,
        lambda z: f"{berichtsname(z)}: Weitergabe an {z.empfaenger} eingetragen",
        zum_bericht,
    )
    lies(
        select(
            Vorschrift.freigegeben_am.label("zeit"),
            Vorschrift.freigegeben_von.label("name"),
            Vorschrift.freigegeben_rolle.label("rolle"),
            Vorschrift.version,
        ),
        Vorschrift.freigegeben_kennung,
        Vorschrift.freigegeben_am,
        lambda z: f"Rechenvorschrift {z.version} freigegeben",
        lambda _: "/rechenvorschriften",
    )
    return sorted(gefunden, key=lambda h: h.zeit, reverse=True)[:HANDLUNGEN]


# --- Rechenvorschriften ------------------------------------------------------------------


def _nicht_nachgerechnet(sitzung: Session) -> int:
    gerechnet = (
        select(FaktKennwertDatei.messdatei_key)
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .where(
            DimMessdatei.buch_id == Datei.id,
            FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung,
            FaktKennwertDatei.version == VERSION,
        )
        .exists()
    )
    return sitzung.scalars(
        select(func.count())
        .select_from(Datei)
        .where(Datei.status == "geprueft", ~Datei.deleted, ~gerechnet)
    ).one()


def rechenvorschriften(sitzung: Session) -> m.Rechenvorschriften:
    je_version = {
        zeile[0]: zeile[1]
        for zeile in sitzung.execute(
            select(FaktKennwertDatei.version, func.count())
            .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
            .where(FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung)
            .group_by(FaktKennwertDatei.version)
        )
    }
    bekannt = {v.version: v for v in sitzung.scalars(select(Vorschrift))}
    versionen = [
        m.Rechenvorschrift(
            version=version,
            installiert=version == VERSION,
            freigegeben_am=v.freigegeben_am if v else None,
            freigegeben_von=v.freigegeben_von if v else None,
            bemerkung=v.bemerkung if v else None,
            dateien=je_version.get(version, 0),
            quelltext=version == VERSION or bool(v and v.quelltext),
        )
        for version in sorted(bekannt.keys() | {VERSION}, reverse=True)
        for v in [bekannt.get(version)]
    ]
    return m.Rechenvorschriften(
        installiert=VERSION,
        geprueft=sitzung.scalars(
            select(func.count())
            .select_from(Datei)
            .where(Datei.status == "geprueft", ~Datei.deleted)
        ).one(),
        nicht_nachgerechnet=_nicht_nachgerechnet(sitzung),
        versionen=versionen,
    )


def quelltext(sitzung: Session, version: str) -> m.Quelltext | None:
    """Der abgelegte Quelltext einer Version, für die installierte notfalls der installierte."""
    v = sitzung.get(Vorschrift, version)
    herkunft: Literal["abgelegt", "installiert"]
    if v is not None and v.quelltext is not None:
        dateien, gefunden, am, herkunft = v.quelltext, v.stellen or [], v.quelltext_am, "abgelegt"
    elif version == VERSION:
        dateien = herkunft_quelltext()
        gefunden, am, herkunft = [asdict(s) for s in stellen(dateien)], None, "installiert"
    else:
        return None
    installiert = herkunft_quelltext() if version == VERSION else None
    return m.Quelltext(
        version=version,
        herkunft=herkunft,
        abgelegt_am=am,
        weicht_ab=installiert is not None and fingerabdruck(installiert) != fingerabdruck(dateien),
        dateien=[m.Quelldatei(name=name, inhalt=inhalt) for name, inhalt in dateien.items()],
        stellen=[m.Stelle.model_validate(s) for s in gefunden],
    )


# --- Stand -------------------------------------------------------------------------------


def _zeit(wert: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(wert)
    except TypeError, ValueError:
        return None


def messrechner(sitzung: Session, speicher: Speicher) -> list[m.Messrechner]:
    """Je Prüfstand das letzte Lebenszeichen des Übergabedienstes."""
    zeichen: dict[str, dict[str, Any]] = {}
    for schluessel in speicher.schluessel(f"{LEBENSZEICHEN}/"):
        roh = speicher.lies(schluessel)
        if roh is not None:
            inhalt = json.loads(roh)
            zeichen[str(inhalt.get("pruefstand"))] = inhalt
    bekannt = set(sitzung.scalars(select(Pruefstand.name))) - {"unbekannt"}
    # .all(): dict() nähme das Ergebnis sonst als Zuordnung und scheiterte
    geloescht: dict[str, int] = dict(
        sitzung.execute(
            select(Pruefstand.name, func.count())
            .select_from(Fassung)
            .join(Datei, Datei.id == Fassung.datei_id)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .where(Fassung.lokal_geloescht_am.is_not(None), Fassung.nummer == _hoechste)
            .group_by(Pruefstand.name)
        ).all()
    )
    return [
        m.Messrechner(
            pruefstand=name,
            letzter_kontakt=_zeit(zeichen.get(name, {}).get("zeit")),
            laufend=[m.Laufend.model_validate(x) for x in zeichen.get(name, {}).get("laufend", [])],
            wartet_auf_hochladen=zeichen.get(name, {}).get("wartet_auf_hochladen"),
            wartend=[m.Wartend.model_validate(w) for w in zeichen.get(name, {}).get("wartend", [])],
            wartet_auf_quittung=zeichen.get(name, {}).get("wartet_auf_quittung"),
            lokal_vorhanden=zeichen.get(name, {}).get("lokal_vorhanden"),
            freier_platz_byte=zeichen.get(name, {}).get("freier_platz_byte"),
            aufbewahrung_tage=zeichen.get(name, {}).get("aufbewahrung_tage"),
            lokal_geloescht=geloescht.get(name, 0),
        )
        for name in sorted(bekannt | zeichen.keys())
    ]


def liegen_geblieben(speicher: Speicher) -> list[m.LiegenGeblieben]:
    """Vorläufige Dateien, die ein Übergabedienst als liegen geblieben gemeldet hat."""
    meldungen = []
    for schluessel in sorted(speicher.schluessel(f"{MELDUNGEN}/")):
        roh = speicher.lies(schluessel)
        if roh is None:
            continue
        inhalt = json.loads(roh)
        if inhalt.get("art") != "liegen_geblieben" or inhalt.get("erledigt"):
            continue
        entscheid = speicher.lies(schluessel_entscheid(inhalt["pruefstand"], inhalt["datei"]))
        if entscheid is not None:
            gewaehlt = json.loads(entscheid)
            inhalt |= {
                "entscheid": gewaehlt.get("entscheid"),
                "entschieden_von": gewaehlt.get("wer"),
                "entschieden_am": gewaehlt.get("zeit"),
            }
        meldungen.append(m.LiegenGeblieben.model_validate(inhalt))
    return meldungen


def abgleiche(sitzung: Session, anzahl: int) -> list[m.AbgleichAus]:
    return [
        m.AbgleichAus.model_validate(lauf, from_attributes=True)
        for lauf in sitzung.scalars(
            select(Abgleichslauf).order_by(Abgleichslauf.id.desc()).limit(anzahl)
        )
    ]


OHNE_KONTAKT_S = 3600  # so lange darf ein Messrechner schweigen
ABGLEICH_FAELLIG_S = 3600


def _meldungen(
    s: m.Stand,
    quarantaene: list[Datei],
    erste_datei: datetime | None,
) -> list[m.Meldung]:
    """Wo jemand hinsehen muss, und wer. Fachliches geht an pruefen, Technisches an verwaltung."""
    meldungen = [
        m.Meldung(
            art="quarantaene",
            zustaendig="pruefen",
            text=f"{d.schluessel.rsplit('/', 1)[-1]}: {d.quarantaene_grund}",
            verweis=f"/dateien/{d.id}",
            seit=d.eingegangen_am,
        )
        for d in quarantaene
    ]
    meldungen += [
        m.Meldung(
            art="liegen_geblieben",
            zustaendig="pruefen",
            text=f"{g.pruefstand}: {g.datei} ist liegen geblieben, übergeben oder verwerfen?",
            verweis="/",
            seit=g.gemeldet_am,
        )
        for g in s.liegen_geblieben
        if g.entscheid is None
    ]
    meldungen += [
        m.Meldung(
            art="fehlgeschlagen",
            zustaendig="verwaltung",
            text=f"{f.schluessel.rsplit('/', 1)[-1]}: {f.fehler}",
            verweis=f"/dateien/{f.datei_id}",
            seit=f.fehler_am,
        )
        for f in s.fehlgeschlagen
    ]
    for rechner in s.messrechner:
        alter = (
            (s.zeit - rechner.letzter_kontakt).total_seconds() if rechner.letzter_kontakt else None
        )
        if alter is None or alter > OHNE_KONTAKT_S:
            meldungen.append(
                m.Meldung(
                    art="messrechner",
                    zustaendig="verwaltung",
                    text=f"Der Messrechner von {rechner.pruefstand} meldet sich nicht",
                    verweis="/",
                    seit=rechner.letzter_kontakt,
                )
            )
        elif rechner.wartet_auf_hochladen:
            aelteste = rechner.wartend[0] if rechner.wartend else None
            meldungen.append(
                m.Meldung(
                    art="nicht_hochgeladen",
                    zustaendig="verwaltung",
                    text=f"{rechner.pruefstand}: {rechner.wartet_auf_hochladen} fertige Dateien "
                    "gehen nicht hoch" + (f", zuletzt «{aelteste.fehler}»" if aelteste else ""),
                    verweis="/",
                    seit=aelteste.fertig_seit if aelteste else None,
                )
            )
    for lauf in s.profillaeufe:
        if lauf.zustand == "stockt":
            meldungen.append(
                m.Meldung(
                    art="profil_stockt",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch} auf {lauf.pruefstand} stockt, Lastzyklus "
                    f"{lauf.letzter_lastzyklus} von {lauf.lastzyklen_geplant or '?'}",
                    verweis=f"/versuche/{lauf.versuch_id}",
                    seit=lauf.seit,
                )
            )
        if lauf.laufend and lauf.laufend.verletzt:
            meldungen.append(
                m.Meldung(
                    art="regelguete_laufend",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch}, {lauf.laufend.datei} läuft noch: "
                    f"{lauf.laufend.verletzt}",
                    verweis=f"/versuche/{lauf.versuch_id}",
                    seit=lauf.laufend.geaendert,
                )
            )
        juengste = lauf.juengste_ueberschreitungen[:1]
        if juengste and juengste[0].lastzyklus == lauf.letzter_lastzyklus:
            meldungen.append(
                m.Meldung(
                    art="regelguete",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch}, Lastzyklus {juengste[0].lastzyklus}: {juengste[0].text}",
                    verweis=f"/dateien/{juengste[0].datei_id}",
                    seit=lauf.letzter_start,
                )
            )
    if s.mit_loeschvermerk:
        meldungen.append(
            m.Meldung(
                art="fehlt_im_speicher",
                zustaendig="verwaltung",
                text=f"{s.mit_loeschvermerk} verbuchte Dateien fehlen im Speicher",
                verweis="/dateien?status=geloescht",
                seit=None,
            )
        )
    abgleich = s.letzter_abgleich
    # Fällig ist der Abgleich eine Stunde nach dem letzten Lauf. Ohne jeden Lauf zählt die
    # erste Datei: Eine frisch aufgesetzte Umgebung meldet nicht gleich einen Ausfall.
    zuletzt = abgleich.zeit if abgleich else erste_datei
    if zuletzt is not None and (s.zeit - zuletzt).total_seconds() > ABGLEICH_FAELLIG_S:
        meldungen.append(
            m.Meldung(
                art="abgleich",
                zustaendig="verwaltung",
                text="Der Abgleich ist seit über einer Stunde nicht gelaufen. Läuft die Steuerung?",
                verweis="/",
                seit=abgleich.zeit if abgleich else None,
            )
        )
    if not s.version_freigegeben and s.dateien.get("geprueft", 0) > 0:
        meldungen.append(
            m.Meldung(
                art="freigabe",
                zustaendig="fachverantwortung",
                text=f"Rechenvorschrift {s.installierte_version} ist nicht freigegeben",
                verweis="/rechenvorschriften",
                seit=None,
            )
        )
    return meldungen


def ueberwachung(s: m.Stand) -> m.Ueberwachung:
    alter = [
        (s.zeit - r.letzter_kontakt).total_seconds() for r in s.messrechner if r.letzter_kontakt
    ]
    stumm = len(s.messrechner) - len(alter) + sum(1 for a in alter if a > OHNE_KONTAKT_S)
    abgleich = s.letzter_abgleich
    return m.Ueberwachung(
        zeit=s.zeit,
        messrechner=len(s.messrechner),
        messrechner_ohne_kontakt=stumm,
        aeltester_kontakt_s=max(alter, default=None),
        rueckstau=s.rueckstau,
        quarantaene=s.dateien.get("quarantaene", 0),
        fehlgeschlagen=len(s.fehlgeschlagen),
        liegen_geblieben=len(s.liegen_geblieben),
        fehlt_im_speicher=s.mit_loeschvermerk,
        belegt_byte=s.belegt_byte,
        letzter_abgleich_s=(s.zeit - abgleich.zeit).total_seconds() if abgleich else None,
        installierte_version_freigegeben=s.version_freigegeben,
    )


def _stand_weg(sitzung: Session, speicher: Speicher, vorschrift: Vorschrift | None) -> m.StandWeg:
    """Zahlen je Station des Wegs. Liest dazu die Quittungen aus dem Speicher."""
    gueltige = sitzung.execute(
        select(Datei.schluessel, Fassung.sha256, Fassung.abgeholt_am, Fassung.lokal_geloescht_am)
        .join(Fassung, Fassung.datei_id == Datei.id)
        .where(~Datei.deleted, Fassung.nummer == _hoechste)
    ).all()
    quittungen = speicher.schluessel(f"{QUITTUNG}/")

    def zaehle(abfrage: Select[Any]) -> int:
        return int(sitzung.scalars(abfrage).one())

    lebend = ~Datei.deleted
    gerechnet = (
        select(func.count(func.distinct(DimMessdatei.buch_id)))
        .select_from(FaktKennwertDatei)
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .join(Datei, Datei.id == DimMessdatei.buch_id)
        .where(lebend, FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung)
    )
    return m.StandWeg(
        im_speicher=len(gueltige),
        mehrere_fassungen=zaehle(
            select(func.count()).select_from(Datei).where(lebend, _fassungen > 1)
        ),
        quittiert=sum(
            1 for g in gueltige if f"{QUITTUNG}/{g.schluessel}/{g.sha256}.json" in quittungen
        ),
        erkannt=zaehle(
            select(func.count()).select_from(Datei).where(lebend, Datei.versuch_id.is_not(None))
        ),
        messprogramme=zaehle(
            select(func.count(func.distinct(Pruefstand.messprogramm)))
            .select_from(Datei)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .where(lebend, Datei.versuch_id.is_not(None))
        ),
        gerechnet=zaehle(gerechnet),
        in_untersuchung=zaehle(
            select(func.count(func.distinct(Untersuchung.datei_id))).where(
                Untersuchung.beendet_am.is_(None)
            )
        ),
        sichtbar=zaehle(
            gerechnet.join(Vorschrift, Vorschrift.version == FaktKennwertDatei.version).where(
                Vorschrift.freigegeben_am.is_not(None)
            )
        ),
        freigegeben_seit=vorschrift.freigegeben_am if vorschrift else None,
        abgeholt=sum(1 for g in gueltige if g.abgeholt_am),
        lokal_geloescht=sum(1 for g in gueltige if g.lokal_geloescht_am),
    )


def stand(sitzung: Session, speicher: Speicher) -> m.Stand:
    je_status = {
        zeile[0]: zeile[1]
        for zeile in sitzung.execute(
            select(Datei.status, func.count()).where(~Datei.deleted).group_by(Datei.status)
        )
    }
    fehlgeschlagen = [
        m.Fehlgeschlagen(
            datei_id=d.id,
            schluessel=d.schluessel,
            fehler=d.fehler or "",
            fehler_am=d.fehler_am,
            fehlversuche=d.fehlversuche,
        )
        for d in sitzung.scalars(
            select(Datei)
            .where(Datei.fehler.is_not(None), ~Datei.deleted)
            .order_by(Datei.fehler_am.desc())
            .limit(50)
        )
    ]
    letzte = abgleiche(sitzung, 1)
    vorschrift = sitzung.get(Vorschrift, VERSION)
    ergebnis = m.Stand(
        zeit=datetime.now(UTC),
        dateien=je_status,
        mit_loeschvermerk=sitzung.scalars(
            select(func.count()).select_from(Datei).where(Datei.deleted)
        ).one(),
        rueckstau=sitzung.scalars(
            select(func.count())
            .select_from(Datei)
            .where(Datei.status == "eingegangen", Datei.fehler.is_(None), ~Datei.deleted)
        ).one(),
        fehlgeschlagen=fehlgeschlagen,
        messrechner=messrechner(sitzung, speicher),
        liegen_geblieben=liegen_geblieben(speicher),
        meldungen=[],
        letzter_abgleich=letzte[0] if letzte else None,
        belegt_byte=sitzung.scalars(select(func.coalesce(func.sum(Fassung.groesse_byte), 0))).one(),
        installierte_version=VERSION,
        version_freigegeben=bool(vorschrift and vorschrift.freigegeben_am),
        nicht_nachgerechnet=_nicht_nachgerechnet(sitzung),
        weg=_stand_weg(sitzung, speicher, vorschrift),
        profillaeufe=[],
    )
    alle_laeufe = profillaeufe(sitzung, ergebnis.messrechner, ergebnis.zeit)
    ergebnis.profillaeufe = [p for p in alle_laeufe if p.zustand in ("laeuft", "stockt")]
    quarantaene = list(
        sitzung.scalars(
            select(Datei)
            .where(Datei.status == "quarantaene", ~Datei.deleted)
            .order_by(Datei.eingegangen_am.desc())
            .limit(50)
        )
    )
    erste_datei = sitzung.scalars(select(func.min(Datei.eingegangen_am))).one()
    ergebnis.meldungen = _meldungen(ergebnis, quarantaene, erste_datei)
    ergebnis.meldungen += _meldungen_zu_berichten(sitzung)
    return ergebnis


def pruefstaende(sitzung: Session) -> list[m.PruefstandAus]:
    return [
        m.PruefstandAus(id=z[0].id, name=z[0].name, messprogramm=z[0].messprogramm, dateien=z[1])
        for z in sitzung.execute(
            select(Pruefstand, func.count(Datei.id))
            .join(Datei, Datei.pruefstand_id == Pruefstand.id, isouter=True)
            .group_by(Pruefstand.id)
            .order_by(Pruefstand.name)
        )
    ]


# --- Regeln ------------------------------------------------------------------------------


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


def alle_profillaeufe(sitzung: Session, speicher: Speicher) -> m.Profillaeufe:
    return m.Profillaeufe(
        grenzen=GRENZEN,
        laeufe=profillaeufe(sitzung, messrechner(sitzung, speicher), datetime.now(UTC)),
    )


def aenderungen(sitzung: Session, versuch_id: int) -> list[m.AenderungAus]:
    """Was in der Oberfläche am Versuch berichtigt wurde, das Jüngste zuerst."""
    return [
        m.AenderungAus.model_validate(a, from_attributes=True)
        for a in sitzung.scalars(
            select(VersuchAenderung)
            .where(VersuchAenderung.versuch_id == versuch_id)
            .order_by(VersuchAenderung.id.desc())
        )
    ]
