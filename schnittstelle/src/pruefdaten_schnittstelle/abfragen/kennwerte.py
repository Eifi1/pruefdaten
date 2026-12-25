"""Kennwerte und Kollektive einer Datei, dazu das Kollektiv eines Versuchs."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    DimKanal,
    DimKennwertart,
    DimKlasse,
    DimMessdatei,
    DimRegelkreis,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    FaktRegelguete,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_fachlogik.verzeichnis import KANAELE
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.dateien import fassung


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
