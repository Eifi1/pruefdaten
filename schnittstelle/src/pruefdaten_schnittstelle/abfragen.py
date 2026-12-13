"""Liest Buchführung und Kennwerte für die Schnittstelle. Hier wird nichts geändert."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select, text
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
    Pruefstand,
    Versuch,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.verzeichnis import KANAELE, KLASSIERUNGEN
from pruefdaten_plattform import (
    LEBENSZEICHEN,
    MELDUNGEN,
    QUITTUNG,
    VORSCHAU,
    regeln,
    schluessel_entscheid,
)
from pruefdaten_plattform.einheiten import UMRECHNUNG
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m

FEHLGESCHLAGEN = "fehlgeschlagen"  # kein Status der Buchführung: eine Datei mit vermerktem Fehler

_fassungen = select(func.count()).where(Fassung.datei_id == Datei.id).scalar_subquery()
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


def _dateizeile(zeile: Any) -> dict[str, Any]:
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
    }


def dateien(
    sitzung: Session,
    *,
    status: str | None,
    pruefstand: str | None,
    versuch_id: int | None,
    suche: str | None,
    seite: int,
    je_seite: int,
) -> m.Dateiliste:
    bedingungen: list[ColumnElement[bool]] = []
    if status == FEHLGESCHLAGEN:
        bedingungen += [Datei.fehler.is_not(None), ~Datei.deleted]
    elif status == "geloescht":
        bedingungen.append(Datei.deleted.is_(True))
    elif status:
        bedingungen.append(Datei.status == status)
    if pruefstand:
        bedingungen.append(Pruefstand.name == pruefstand)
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
    return m.Dateiliste(gesamt=gesamt, zeilen=[m.Dateizeile(**_dateizeile(z)) for z in zeilen])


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
    hoechste = max((f.nummer for f in fassungen), default=0)
    return m.Dateidetail(
        **_dateizeile(zeile),
        messprogramm=sitzung.get_one(Pruefstand, d.pruefstand_id).messprogramm,
        fehler_am=d.fehler_am,
        fehlversuche=d.fehlversuche,
        geloescht_am=d.deleted_at,
        versuch_daten=m.VersuchKurz.model_validate(versuch, from_attributes=True)
        if versuch
        else None,
        fassungen_liste=[
            m.FassungAus(
                nummer=f.nummer,
                sha256=f.sha256,
                groesse_byte=f.groesse_byte,
                eingegangen_am=f.eingegangen_am,
                speicher_fassung=f.speicher_fassung,
                gueltig=f.nummer == hoechste,
                quittiert=f"{QUITTUNG}/{d.schluessel}/{f.sha256}.json" in quittungen,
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
    return [
        m.VersuchZeile(
            id=z.Versuch.id,
            name=z.Versuch.name,
            auftrag=z.Versuch.auftrag,
            projekt=z.Versuch.projekt,
            pruefling=z.Versuch.pruefling,
            pruefstand=z.pruefstand,
            messprogramm=z.messprogramm,
            dateien=z.dateien,
            geprueft=z.geprueft,
            quarantaene=z.quarantaene,
            erster_start=z.erster_start,
            letzter_start=z.letzter_start,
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
    ("mae", "mittlere Abweichung"),
    ("groesste_abweichung", "grösste Abweichung"),
    ("r2", "R²"),
]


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
                schluessel=schluessel, gruppe=z.signal, bezeichnung=z.kennwert, einheit=z.einheit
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
                    gruppe=f"Regelgüte {z.regelkreis}",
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
    return [
        m.Messrechner(
            pruefstand=name,
            letzter_kontakt=_zeit(zeichen.get(name, {}).get("zeit")),
            wartet_auf_quittung=zeichen.get(name, {}).get("wartet_auf_quittung"),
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
    s: m.Stand, quarantaene: list[Datei], erste_datei: datetime | None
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
    )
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


def regelwerk() -> m.Regeln:
    """Regeln der Klassifizierung und Verzeichnis der Fachlogik, so wie sie installiert sind."""
    return m.Regeln(
        messprogramme=[
            m.Messprogramm(
                name=p.name,
                gruppe=p.gruppe,
                einheit_steht_in=p.einheit,
                kanaele=[
                    m.Zuordnung(kanal=kanal, signal=signal, pflicht=kanal in p.pflicht)
                    for kanal, signal in p.kanaele.items()
                ],
                stammdaten=p.stammdaten,
            )
            for p in regeln.PROGRAMME
        ],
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
