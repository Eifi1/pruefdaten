"""Der Stand der ganzen Plattform auf einen Blick.

Diese Zahlen liest die Oberfläche alle paar Sekunden. Gezählt wird darum in der Datenbank, und
wer nur eine Zahl braucht, fragt nur nach ihr (offen, ueberwachung).
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    DimMessdatei,
    FaktKennwertDatei,
    Fassung,
    Pruefstand,
    Untersuchung,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_datenbank.werte import Status
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.betrieb.meldungen import ohne_kontakt
from pruefdaten_plattform.betrieb.messrechner import liegen_geblieben, messrechner
from pruefdaten_plattform.betrieb.profillauf import GRENZEN
from pruefdaten_plattform.betrieb.profillauf import profillaeufe as lies_profillaeufe
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.gemeinsam import anzahl_fassungen, hoechste_fassung
from pruefdaten_schnittstelle.abfragen.meldungen import meldungen
from pruefdaten_schnittstelle.abfragen.rechenvorschriften import nicht_nachgerechnet

HOECHSTENS = 50  # so viele fehlgeschlagene Dateien kommen einzeln

_LEBEND = ~Datei.deleted
_GESCHEITERT = Datei.fehler.is_not(None) & _LEBEND


def abgleiche(sitzung: Session, anzahl: int) -> list[m.AbgleichAus]:
    return [
        m.AbgleichAus.model_validate(lauf, from_attributes=True)
        for lauf in sitzung.scalars(
            select(Abgleichslauf).order_by(Abgleichslauf.id.desc()).limit(anzahl)
        )
    ]


def offen(sitzung: Session) -> m.Offen:
    z = sitzung.execute(
        select(
            func.count().filter(_LEBEND, Datei.status == "quarantaene").label("quarantaene"),
            func.count().filter(_GESCHEITERT).label("fehlgeschlagen"),
        ).select_from(Datei)
    ).one()
    return m.Offen(quarantaene=z.quarantaene, fehlgeschlagen=z.fehlgeschlagen)


def _je_status(sitzung: Session) -> dict[Status, int]:
    return {
        zeile[0]: zeile[1]
        for zeile in sitzung.execute(
            select(Datei.status, func.count()).where(_LEBEND).group_by(Datei.status)
        )
    }


def _mit_loeschvermerk(sitzung: Session) -> int:
    return sitzung.scalars(select(func.count()).select_from(Datei).where(Datei.deleted)).one()


def _rueckstau(sitzung: Session) -> int:
    return sitzung.scalars(
        select(func.count())
        .select_from(Datei)
        .where(Datei.status == "eingegangen", Datei.fehler.is_(None), _LEBEND)
    ).one()


def _belegt(sitzung: Session) -> int:
    return sitzung.scalars(select(func.coalesce(func.sum(Fassung.groesse_byte), 0))).one()


def ueberwachung(sitzung: Session, speicher: Speicher) -> m.Ueberwachung:
    jetzt = datetime.now(UTC)
    rechner = messrechner(sitzung, speicher)
    zahlen = offen(sitzung)
    abgleich = next(iter(abgleiche(sitzung, 1)), None)
    vorschrift = sitzung.get(Vorschrift, VERSION)
    return m.Ueberwachung(
        zeit=jetzt,
        messrechner=len(rechner),
        messrechner_ohne_kontakt=sum(ohne_kontakt(r, jetzt) for r in rechner),
        aeltester_kontakt_s=max(
            ((jetzt - r.letzter_kontakt).total_seconds() for r in rechner if r.letzter_kontakt),
            default=None,
        ),
        rueckstau=_rueckstau(sitzung),
        quarantaene=zahlen.quarantaene,
        fehlgeschlagen=zahlen.fehlgeschlagen,
        liegen_geblieben=len(liegen_geblieben(speicher)),
        fehlt_im_speicher=_mit_loeschvermerk(sitzung),
        belegt_byte=_belegt(sitzung),
        letzter_abgleich_s=(jetzt - abgleich.zeit).total_seconds() if abgleich else None,
        installierte_version_freigegeben=bool(vorschrift and vorschrift.freigegeben_am),
    )


def _stand_weg(sitzung: Session, vorschrift: Vorschrift | None) -> m.StandWeg:
    """Zahlen je Station des Wegs."""
    dateien = sitzung.execute(
        select(
            func.count().label("im_speicher"),
            func.count(Fassung.quittiert_am).label("quittiert"),
            func.count(Fassung.abgeholt_am).label("abgeholt"),
            func.count(Fassung.lokal_geloescht_am).label("lokal_geloescht"),
            func.count(Datei.versuch_id).label("erkannt"),
            func.count(func.distinct(Pruefstand.messprogramm))
            .filter(Datei.versuch_id.is_not(None))
            .label("messprogramme"),
            func.count().filter(anzahl_fassungen > 1).label("mehrere_fassungen"),
        )
        .select_from(Datei)
        .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
        .join(Fassung, (Fassung.datei_id == Datei.id) & (Fassung.nummer == hoechste_fassung))
        .where(_LEBEND)
    ).one()
    gerechnet = sitzung.execute(
        select(
            func.count(func.distinct(DimMessdatei.buch_id)).label("gerechnet"),
            func.count(func.distinct(DimMessdatei.buch_id))
            .filter(Vorschrift.freigegeben_am.is_not(None))
            .label("sichtbar"),
        )
        .select_from(FaktKennwertDatei)
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .join(Datei, Datei.id == DimMessdatei.buch_id)
        .outerjoin(Vorschrift, Vorschrift.version == FaktKennwertDatei.version)
        .where(_LEBEND, FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung)
    ).one()
    return m.StandWeg(
        **dateien._mapping,
        **gerechnet._mapping,
        in_untersuchung=sitzung.scalars(
            select(func.count(func.distinct(Untersuchung.datei_id))).where(
                Untersuchung.beendet_am.is_(None)
            )
        ).one(),
        freigegeben_seit=vorschrift.freigegeben_am if vorschrift else None,
    )


def stand(sitzung: Session, speicher: Speicher) -> m.Stand:
    jetzt = datetime.now(UTC)
    vorschrift = sitzung.get(Vorschrift, VERSION)
    rechner = messrechner(sitzung, speicher)
    ergebnis = m.Stand(
        zeit=jetzt,
        dateien=_je_status(sitzung),
        mit_loeschvermerk=_mit_loeschvermerk(sitzung),
        rueckstau=_rueckstau(sitzung),
        fehlgeschlagen=[
            m.Fehlgeschlagen(
                datei_id=d.id,
                schluessel=d.schluessel,
                fehler=d.fehler or "",
                fehler_am=d.fehler_am,
                fehlversuche=d.fehlversuche,
            )
            for d in sitzung.scalars(
                select(Datei).where(_GESCHEITERT).order_by(Datei.fehler_am.desc()).limit(HOECHSTENS)
            )
        ],
        messrechner=rechner,
        liegen_geblieben=liegen_geblieben(speicher),
        meldungen=[],
        letzter_abgleich=next(iter(abgleiche(sitzung, 1)), None),
        belegt_byte=_belegt(sitzung),
        installierte_version=VERSION,
        version_freigegeben=bool(vorschrift and vorschrift.freigegeben_am),
        nicht_nachgerechnet=nicht_nachgerechnet(sitzung),
        weg=_stand_weg(sitzung, vorschrift),
        profillaeufe=lies_profillaeufe(sitzung, rechner, jetzt, nur_offene=True),
    )
    ergebnis.meldungen = meldungen(sitzung, ergebnis)
    return ergebnis


def profillaeufe(
    sitzung: Session, speicher: Speicher, versuch_id: int | None = None
) -> m.Profillaeufe:
    """Alle Dauerläufe, oder nur der eine."""
    return m.Profillaeufe(
        grenzen=GRENZEN,
        laeufe=lies_profillaeufe(
            sitzung, messrechner(sitzung, speicher), datetime.now(UTC), versuch_id=versuch_id
        ),
    )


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
