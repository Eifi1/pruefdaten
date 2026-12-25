"""Versuche, ihr Verlauf und was an ihnen berichtigt wurde."""

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Pruefstand, Versuch, VersuchAenderung
from pruefdaten_fachlogik.verzeichnis import KENNWERTNAMEN, NACH_SIGNAL, REGELKREISE
from pruefdaten_schnittstelle import modelle as m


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
