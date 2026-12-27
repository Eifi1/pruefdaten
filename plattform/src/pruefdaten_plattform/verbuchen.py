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
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    DimMessdatei,
    Ereignis,
    Fassung,
    Pruefstand,
)
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform import (
    ABGEBROCHEN,
    FERTIG_SEIT,
    LEBENSZEICHEN,
    PRUEFSTAND_UNBEKANNT,
    QUITTUNG,
    ROHDATEN,
    dateiname,
    pruefstand_aus,
    schluessel_quittung,
)
from pruefdaten_plattform.aufbau import trage_aufbau_nach
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von
from pruefdaten_plattform.rueckweg import berichte_nachholen
from pruefdaten_plattform.speicher import Bestand
from pruefdaten_plattform.zugriff import Zugriff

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


# So lange bleiben alte Fassungen eines Lebenszeichens, zum Nachsehen. Nicht länger: Mit jeder
# wird das nächste Lebenszeichen teurer (Zahlen in docs/betriebshandbuch.md)
LEBENSZEICHEN_BLEIBEN = timedelta(hours=1)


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


@dataclass(frozen=True)
class _Offen:
    """Eine verbuchte Fassung und die Quittung, die dazugehört."""

    fassung_id: int
    ziel: str
    inhalt: bytes
    vermerkt: bool  # die Buchführung kennt die Quittung schon


def _quittiert_am(inhalt: bytes | None) -> datetime | None:
    """Wann eine Quittung entstand, die schon im Speicher liegt."""
    try:
        return _zeitpunkt(json.loads(inhalt or b"{}").get("quittiert_am"))
    except ValueError, AttributeError, TypeError:
        return None


def verbuche(
    zugriff: Zugriff,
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
        bestand = zugriff.speicher.bestand(schluessel).get(schluessel, Bestand([]))
    ergebnis = Verbucht(schluessel)
    offen: list[_Offen] = []

    with zugriff.sitzungen.begin() as sitzung:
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
            merkmale = zugriff.speicher.merkmale(schluessel, objekt.kennung)
            neu = Fassung(
                datei_id=datei.id,
                nummer=nummer,
                speicher_fassung=objekt.kennung,
                sha256=zugriff.speicher.pruefsumme(schluessel, objekt.kennung),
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
            # Ein technischer Fehler der alten Fassung hielte die neue sonst zurück
            datei.fehler, datei.fehler_am, datei.fehlversuche = None, None, 0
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
        offen = [
            _Offen(
                f.id,
                schluessel_quittung(schluessel, f.sha256),
                _quittung(schluessel, f, jetzt),
                vermerkt=f.quittiert_am is not None,
            )
            for f in gebucht
        ]

    # Erst nach dem Abschluss der Transaktion: Eine Quittung gibt es nur für Verbuchtes.
    # Scheitert das Schreiben, holt der nächste Anstoss oder der Abgleich es nach.
    if quittungen is None:
        quittungen = zugriff.speicher.schluessel(f"{QUITTUNG}/{schluessel}/")
    quittiert: dict[int, datetime] = {}
    for o in offen:
        if o.ziel not in quittungen:
            zugriff.speicher.schreibe(o.ziel, o.inhalt)
            quittungen.add(o.ziel)
            ergebnis.quittiert.append(dateiname(o.ziel).removesuffix(".json"))
            quittiert[o.fassung_id] = jetzt
        elif not o.vermerkt:
            quittiert[o.fassung_id] = _quittiert_am(zugriff.speicher.lies(o.ziel)) or jetzt
    if quittiert:
        with zugriff.sitzungen.begin() as sitzung:
            for fassung_id, am in quittiert.items():
                sitzung.execute(
                    update(Fassung).where(Fassung.id == fassung_id).values(quittiert_am=am)
                )
    return ergebnis


def hole_zurueck(zugriff: Zugriff, schluessel: str, wer: Wer) -> Verbucht:
    """Holt eine Datei zurück, die im Speicher nur einen Löschvermerk hat.

    Der Speicher behält jede Fassung. Liegt obenauf nur ein Löschvermerk, nimmt diese
    Funktion ihn weg und verbucht neu: Der Löschvermerk der Buchführung fällt dann auch.
    LookupError, wenn die Fassungen selbst fehlen: Dann hilft nur der Spiegel.
    """
    bestand = zugriff.speicher.bestand(schluessel).get(schluessel, Bestand([]))
    if not bestand.fassungen:
        raise LookupError("Im Speicher liegt keine Fassung mehr, nur der Spiegel hat sie noch")
    if bestand.geloescht:
        zugriff.speicher.entferne_loeschvermerk(schluessel)
    return verbuche(zugriff, schluessel, wer=wer)


def abgleich(
    zugriff: Zugriff,
    *,
    vorsatz: str = f"{ROHDATEN}/",
    wer: Wer = "abgleich",
    jetzt: datetime | None = None,
) -> Abgleich:
    """Vergleicht alle Schlüssel unter dem Vorsatz mit der Buchführung und gleicht aus."""
    im_speicher = zugriff.speicher.bestand(vorsatz)
    quittungen = zugriff.speicher.schluessel(f"{QUITTUNG}/{vorsatz}")
    with zugriff.sitzungen() as sitzung:
        zeilen = sitzung.execute(
            select(
                Datei.schluessel,
                Datei.deleted,
                Fassung.speicher_fassung,
                Fassung.sha256,
                Fassung.quittiert_am,
            )
            .join(Fassung, Fassung.datei_id == Datei.id, isouter=True)
            .where(Datei.schluessel.startswith(vorsatz, autoescape=True))
        ).all()
    gebucht: dict[str, tuple[bool, set[str], set[str]]] = {}
    unvermerkt: set[str] = set()  # die Buchführung weiss von einer Quittung noch nichts
    for schluessel, geloescht, kennung, summe, quittiert_am in zeilen:
        _, kennungen, summen = gebucht.setdefault(schluessel, (geloescht, set(), set()))
        if kennung is not None:
            kennungen.add(kennung)
            summen.add(summe)
            if quittiert_am is None:
                unvermerkt.add(schluessel)

    bericht = Abgleich()
    for schluessel in sorted(im_speicher.keys() | gebucht.keys()):
        bestand = im_speicher.get(schluessel, Bestand([]))
        geloescht, kennungen, summen = gebucht.get(schluessel, (False, set(), set()))
        fehlt = bestand.geloescht or not bestand.fassungen
        stimmt = (
            {f.kennung for f in bestand.fassungen} <= kennungen
            and fehlt == geloescht
            and schluessel not in unvermerkt
            and all(schluessel_quittung(schluessel, summe) in quittungen for summe in summen)
        )
        if stimmt:
            continue
        ergebnis = verbuche(
            zugriff,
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
    bericht.berichte = berichte_nachholen(zugriff)
    try:  # Nebensache: Ein Fehler darf den Abgleich nicht aufhalten
        bericht.aufbau_nachgetragen = trage_aufbau_nach(zugriff)
    except Exception:
        log.warning("Der Aufbau älterer Fassungen ist nicht nachgetragen", exc_info=True)
    # Die Regel im Speicher (infra/einrichten.py) kennt nur ganze Tage, und RustFS hat sie in
    # der Entwicklung nicht ausgeführt. Darum räumt der Abgleich selbst auf.
    bericht.alte_lebenszeichen = zugriff.speicher.loesche_alte_fassungen(
        f"{LEBENSZEICHEN}/", (jetzt or datetime.now(UTC)) - LEBENSZEICHEN_BLEIBEN
    )
    with zugriff.sitzungen.begin() as sitzung:  # auch ein Lauf ohne Befund wird festgehalten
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
