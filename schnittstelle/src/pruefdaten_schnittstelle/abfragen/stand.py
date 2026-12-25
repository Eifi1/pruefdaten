"""Der Stand der ganzen Plattform auf einen Blick."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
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
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import QUITTUNG
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.gemeinsam import anzahl_fassungen, hoechste_fassung
from pruefdaten_schnittstelle.abfragen.meldungen import (
    OHNE_KONTAKT_S,
    meldungen_zu_berichten,
    meldungen_zum_stand,
)
from pruefdaten_schnittstelle.abfragen.messrechner import liegen_geblieben, messrechner
from pruefdaten_schnittstelle.abfragen.rechenvorschriften import nicht_nachgerechnet
from pruefdaten_schnittstelle.profillauf import profillaeufe


def abgleiche(sitzung: Session, anzahl: int) -> list[m.AbgleichAus]:
    return [
        m.AbgleichAus.model_validate(lauf, from_attributes=True)
        for lauf in sitzung.scalars(
            select(Abgleichslauf).order_by(Abgleichslauf.id.desc()).limit(anzahl)
        )
    ]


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
        .where(~Datei.deleted, Fassung.nummer == hoechste_fassung)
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
            select(func.count()).select_from(Datei).where(lebend, anzahl_fassungen > 1)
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
        nicht_nachgerechnet=nicht_nachgerechnet(sitzung),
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
    ergebnis.meldungen = meldungen_zum_stand(ergebnis, quarantaene, erste_datei)
    ergebnis.meldungen += meldungen_zu_berichten(sitzung)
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
