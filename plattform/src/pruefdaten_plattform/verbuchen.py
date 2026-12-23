"""Verbuchen: Was im Objektspeicher liegt, steht in der Buchführung.

Die Meldung des Speichers ist nur der Anstoss. Verbucht wird, was der Speicher zu dem
Schlüssel tatsächlich hat. Deshalb schadet es nicht, wenn eine Meldung doppelt kommt, in
falscher Reihenfolge oder von jemand anderem als dem Speicher.

Der Abgleich macht dasselbe für alle Schlüssel und fängt so verlorene Meldungen auf. Er
setzt ausserdem den Löschvermerk, wenn eine verbuchte Datei im Speicher fehlt, und verbucht
Berichte des Übergabedienstes, deren Meldung verloren ging.

Nach dem Verbuchen geht die Quittung in den Speicher. Sie erlaubt dem Messrechner, die
Datei nach seiner Frist lokal zu löschen.
"""

import dataclasses
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    DimMessdatei,
    Ereignis,
    Fassung,
    Pruefstand,
)
from pruefdaten_plattform import (
    ABGEBROCHEN,
    FERTIG_SEIT,
    LEBENSZEICHEN,
    PRUEFSTAND_UNBEKANNT,
    QUITTUNG,
    ROHDATEN,
    pruefstand_aus,
    schluessel_quittung,
)
from pruefdaten_plattform.aufbau import trage_aufbau_nach
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von
from pruefdaten_plattform.rueckweg import berichte_nachholen
from pruefdaten_plattform.speicher import Bestand, Speicher

type Sitzungen = sessionmaker[Session]
log = logging.getLogger(__name__)


@dataclass
class Verbucht:
    schluessel: str
    datei_id: int | None = None
    neue_fassungen: list[int] = field(default_factory=list)
    quittiert: list[str] = field(default_factory=list)  # Prüfsummen mit neuer Quittung
    fehlt_im_speicher: bool = False

    @property
    def geaendert(self) -> bool:
        return bool(self.neue_fassungen or self.quittiert)


# So lange bleiben alte Fassungen eines Lebenszeichens, zum Nachsehen
LEBENSZEICHEN_BLEIBEN = timedelta(days=1)


@dataclass
class Abgleich:
    nachverbucht: list[str] = field(default_factory=list)
    nachquittiert: list[str] = field(default_factory=list)
    fehlt_im_speicher: list[str] = field(default_factory=list)
    wieder_da: list[str] = field(default_factory=list)
    berichte: list[str] = field(default_factory=list)  # nachgeholte Berichte vom Messrechner
    alte_lebenszeichen: int = 0  # gelöschte alte Fassungen, siehe NUR_JUENGSTE
    # Fassungen, deren Aufbau nachgetragen wurde (untersucht vor Migration 0016)
    aufbau_nachgetragen: list[str] = field(default_factory=list)


def _pruefstand(sitzung: Session, name: str) -> int:
    gesucht = select(Pruefstand.id).where(Pruefstand.name == name)
    vorhanden = sitzung.scalars(gesucht).one_or_none()
    if vorhanden is not None:
        return vorhanden
    # Legt gleichzeitig jemand denselben Prüfstand an, gewinnt einer, und beide lesen ihn
    sitzung.execute(insert(Pruefstand).values(name=name).on_conflict_do_nothing())
    return sitzung.scalars(gesucht).one()


def _datei(sitzung: Session, schluessel: str, *, anlegen: bool) -> Datei | None:
    """Die Datei, gesperrt bis zum Ende der Transaktion."""
    gesucht = select(Datei).where(Datei.schluessel == schluessel).with_for_update()
    datei = sitzung.scalars(gesucht).one_or_none()
    if datei is None and anlegen:
        pruefstand = _pruefstand(sitzung, pruefstand_aus(schluessel) or PRUEFSTAND_UNBEKANNT)
        sitzung.execute(
            insert(Datei)
            .values(schluessel=schluessel, pruefstand_id=pruefstand)
            .on_conflict_do_nothing()
        )
        datei = sitzung.scalars(gesucht).one()
    return datei


def _zeitpunkt(text: str | None) -> datetime | None:
    """Eine Zeit aus einem Merkmal. Was sich nicht lesen lässt, bleibt leer."""
    try:
        zeit = datetime.fromisoformat(text) if text else None
    except ValueError:
        return None
    return zeit if zeit is None or zeit.tzinfo else zeit.replace(tzinfo=UTC)


def _quittung(schluessel: str, fassung: Fassung, jetzt: datetime) -> bytes:
    return json.dumps(
        {
            "schluessel": schluessel,
            "sha256": fassung.sha256,
            "fassung": fassung.nummer,
            "groesse_byte": fassung.groesse_byte,
            "verbucht_am": fassung.eingegangen_am.isoformat(),
            "quittiert_am": jetzt.isoformat(),
        },
        indent=1,
    ).encode()


def verbuche(
    sitzungen: Sitzungen,
    speicher: Speicher,
    schluessel: str,
    *,
    wer: Wer = "eingang",
    bestand: Bestand | None = None,
    quittungen: set[str] | None = None,
    jetzt: datetime | None = None,
) -> Verbucht:
    """Bringt die Buchführung für einen Schlüssel auf den Stand des Speichers.

    bestand und quittungen gibt der Abgleich mit, der beides schon für alle Schlüssel
    gelesen hat. Sonst fragt die Funktion den Speicher selbst.
    """
    jetzt = jetzt or datetime.now(UTC)
    if bestand is None:
        bestand = speicher.bestand(schluessel).get(schluessel, Bestand([]))
    ergebnis = Verbucht(schluessel)
    quittierbar: list[tuple[str, bytes]] = []

    with sitzungen.begin() as sitzung:
        datei = _datei(sitzung, schluessel, anlegen=bool(bestand.fassungen))
        if datei is None:
            return ergebnis  # weder im Speicher noch in der Buchführung
        ergebnis.datei_id = datei.id
        gebucht = list(sitzung.scalars(select(Fassung).where(Fassung.datei_id == datei.id)))
        bekannt = {f.speicher_fassung for f in gebucht}
        nummer = max((f.nummer for f in gebucht), default=0)

        for objekt in bestand.fassungen:
            if objekt.kennung in bekannt:
                continue
            nummer += 1
            merkmale = speicher.merkmale(schluessel, objekt.kennung)
            neu = Fassung(
                datei_id=datei.id,
                nummer=nummer,
                speicher_fassung=objekt.kennung,
                sha256=speicher.pruefsumme(schluessel, objekt.kennung),
                groesse_byte=objekt.groesse_byte,
                eingegangen_am=jetzt,
                abgebrochen=merkmale.get(ABGEBROCHEN) == "ja",
                fertig_am=_zeitpunkt(merkmale.get(FERTIG_SEIT)),
            )
            sitzung.add(neu)
            gebucht.append(neu)
            ergebnis.neue_fassungen.append(nummer)

        if ergebnis.neue_fassungen:
            erste = nummer == len(ergebnis.neue_fassungen)
            sitzung.add(
                Ereignis(
                    datei_id=datei.id,
                    zeit=jetzt,
                    status_alt=None if erste else datei.status,
                    status_neu="eingegangen",
                    grund=f"Fassung {nummer} eingegangen"
                    if erste
                    else f"Nachlieferung: Fassung {nummer} ersetzt Fassung "
                    f"{nummer - len(ergebnis.neue_fassungen)}",
                    wer=name_von(wer),
                    wer_kennung=kennung_von(wer),
                )
            )
            # Die Kennwerte der alten Fassung gelten ab jetzt nicht mehr
            datei.status = "eingegangen"
            datei.quarantaene_grund = None
            sitzung.execute(
                update(DimMessdatei)
                .where(DimMessdatei.buch_id == datei.id)
                .values(gueltige_fassung=nummer)
            )

        ergebnis.fehlt_im_speicher = bestand.geloescht or not bestand.fassungen
        if ergebnis.fehlt_im_speicher != datei.deleted:
            datei.deleted = ergebnis.fehlt_im_speicher
            datei.deleted_at = jetzt if ergebnis.fehlt_im_speicher else None
            sitzung.add(
                Ereignis(
                    datei_id=datei.id,
                    zeit=jetzt,
                    status_alt=datei.status,
                    status_neu=datei.status,
                    grund="Fehlt im Speicher" if datei.deleted else "Wieder im Speicher",
                    wer=name_von(wer),
                    wer_kennung=kennung_von(wer),
                )
            )
        sitzung.flush()
        quittierbar = [
            (schluessel_quittung(schluessel, f.sha256), _quittung(schluessel, f, jetzt))
            for f in gebucht
        ]

    # Erst nach dem Abschluss der Transaktion: Eine Quittung gibt es nur für Verbuchtes.
    # Scheitert das Schreiben, holt der nächste Anstoss oder der Abgleich es nach.
    if quittungen is None:
        quittungen = speicher.schluessel(f"{QUITTUNG}/{schluessel}/")
    for ziel, inhalt in quittierbar:
        if ziel not in quittungen:
            speicher.schreibe(ziel, inhalt)
            quittungen.add(ziel)
            ergebnis.quittiert.append(ziel.rsplit("/", 1)[-1].removesuffix(".json"))
    return ergebnis


def hole_zurueck(sitzungen: Sitzungen, speicher: Speicher, schluessel: str, wer: Wer) -> Verbucht:
    """Holt eine Datei zurück, die im Speicher nur einen Löschvermerk hat.

    Der Speicher behält jede Fassung. Liegt obenauf nur ein Löschvermerk, nimmt diese
    Funktion ihn weg und verbucht neu: Der Löschvermerk der Buchführung fällt dann auch.
    LookupError, wenn die Fassungen selbst fehlen: Dann hilft nur der Spiegel.
    """
    bestand = speicher.bestand(schluessel).get(schluessel, Bestand([]))
    if not bestand.fassungen:
        raise LookupError("Im Speicher liegt keine Fassung mehr, nur der Spiegel hat sie noch")
    if bestand.geloescht:
        speicher.entferne_loeschvermerk(schluessel)
    return verbuche(sitzungen, speicher, schluessel, wer=wer)


def abgleich(
    sitzungen: Sitzungen,
    speicher: Speicher,
    *,
    vorsatz: str = f"{ROHDATEN}/",
    wer: Wer = "abgleich",
    jetzt: datetime | None = None,
) -> Abgleich:
    """Vergleicht alle Schlüssel unter dem Vorsatz mit der Buchführung und gleicht aus."""
    im_speicher = speicher.bestand(vorsatz)
    quittungen = speicher.schluessel(f"{QUITTUNG}/{vorsatz}")
    with sitzungen() as sitzung:
        zeilen = sitzung.execute(
            select(Datei.schluessel, Datei.deleted, Fassung.speicher_fassung, Fassung.sha256)
            .join(Fassung, Fassung.datei_id == Datei.id, isouter=True)
            .where(Datei.schluessel.startswith(vorsatz, autoescape=True))
        ).all()
    gebucht: dict[str, tuple[bool, set[str], set[str]]] = {}
    for schluessel, geloescht, kennung, summe in zeilen:
        _, kennungen, summen = gebucht.setdefault(schluessel, (geloescht, set(), set()))
        if kennung is not None:
            kennungen.add(kennung)
            summen.add(summe)

    bericht = Abgleich()
    for schluessel in sorted(im_speicher.keys() | gebucht.keys()):
        bestand = im_speicher.get(schluessel, Bestand([]))
        geloescht, kennungen, summen = gebucht.get(schluessel, (False, set(), set()))
        fehlt = bestand.geloescht or not bestand.fassungen
        stimmt = (
            {f.kennung for f in bestand.fassungen} <= kennungen
            and fehlt == geloescht
            and all(schluessel_quittung(schluessel, summe) in quittungen for summe in summen)
        )
        if stimmt:
            continue
        ergebnis = verbuche(
            sitzungen,
            speicher,
            schluessel,
            wer=wer,
            bestand=bestand,
            quittungen=quittungen,
            jetzt=jetzt,
        )
        if ergebnis.neue_fassungen:
            bericht.nachverbucht.append(schluessel)
        elif ergebnis.quittiert:
            bericht.nachquittiert.append(schluessel)
        if fehlt and not geloescht:
            bericht.fehlt_im_speicher.append(schluessel)
        if geloescht and not fehlt:
            bericht.wieder_da.append(schluessel)
    bericht.berichte = berichte_nachholen(sitzungen, speicher)
    # Die Regel im Speicher sollte das schon tun (infra/einrichten.py). RustFS hat sie in
    # der Entwicklung nicht ausgeführt, darum räumt der Abgleich selbst auf.
    try:  # Nebensache: Ein Fehler darf den Abgleich nicht aufhalten
        bericht.aufbau_nachgetragen = trage_aufbau_nach(sitzungen, speicher)
    except Exception:
        log.warning("Der Aufbau älterer Fassungen ist nicht nachgetragen", exc_info=True)
    bericht.alte_lebenszeichen = speicher.loesche_alte_fassungen(
        f"{LEBENSZEICHEN}/", (jetzt or datetime.now(UTC)) - LEBENSZEICHEN_BLEIBEN
    )
    with sitzungen.begin() as sitzung:  # auch ein Lauf ohne Befund wird festgehalten
        sitzung.add(
            Abgleichslauf(
                zeit=jetzt or datetime.now(UTC),
                wer=name_von(wer),
                wer_kennung=kennung_von(wer),
                vorsatz=vorsatz,
                nachverbucht=len(bericht.nachverbucht),
                nachquittiert=len(bericht.nachquittiert),
                fehlt_im_speicher=len(bericht.fehlt_im_speicher),
                wieder_da=len(bericht.wieder_da),
                alte_lebenszeichen=bericht.alte_lebenszeichen,
                schluessel={
                    name: liste
                    for name, liste in dataclasses.asdict(bericht).items()
                    if isinstance(liste, list)
                },
            )
        )
    return bericht


def stand(sitzungen: Sitzungen) -> dict[str, int]:
    """Zahl der Dateien je Status, dazu die Dateien mit Löschvermerk."""
    with sitzungen() as sitzung:
        zeilen = sitzung.execute(
            select(Datei.status, func.count()).where(~Datei.deleted).group_by(Datei.status)
        ).all()
        # dict(zeilen) ginge schief: Ein Abfrageergebnis sieht für dict() wie ein Wörterbuch aus
        je_status: dict[str, int] = {zeile[0]: zeile[1] for zeile in zeilen}
        je_status["mit Löschvermerk"] = sitzung.scalars(
            select(func.count()).select_from(Datei).where(Datei.deleted)
        ).one()
    return je_status
