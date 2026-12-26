"""Verarbeiten: eine verbuchte Datei klassifizieren und auswerten.

  1. Lesen, was zu tun ist: Datei, Prüfstand, gültige Fassung
  2. Die Fassung aus dem Speicher holen und untersuchen, ohne Datenbank
  3. Das Ergebnis in einer Transaktion schreiben: Versuch, Dimensionen, Kennwerte und
     Status «geprüft», oder Quarantäne mit Grund

Kommt während Schritt 2 eine Nachlieferung, wird das Ergebnis verworfen. Die Datei steht
dann wieder auf «eingegangen» und wird mit der neuen Fassung verarbeitet.

Technische Fehler (Speicher oder Datenbank nicht erreichbar) ändern nichts: Die Datei
bleibt «eingegangen» und wird beim nächsten Lauf wieder versucht.

Jeder Lauf steht in buch.untersuchung: Beim Beginn kommt eine Zeile dazu, am Ende tragen
Ergebnis, Zeiten der Schritte und, wo er anhielt, den Schritt. Ein Lauf ohne Ende läuft
noch, oder sein Prozess ist abgestürzt.
"""

import dataclasses
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Datei,
    Ereignis,
    Fassung,
    Pruefstand,
)
from pruefdaten_datenbank.modelle import Untersuchung as Lauf_
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_datenbank.werte import Ergebnis, Schritt, Status
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import kennwerte, schluessel_vorschau
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von
from pruefdaten_plattform.lesen import als_json
from pruefdaten_plattform.regelwerk import lade_regelwerk
from pruefdaten_plattform.untersuchen import (
    LADEN,
    RECHNEN,
    SCHREIBEN,
    Quarantaene,
    Untersuchung,
    untersuche,
)
from pruefdaten_plattform.vorgabe import lege_vorgabe_ab
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_plattform.zuordnung import ordne_zu

WER = "auswertung"
UEBERHOLT: Final = "ueberholt"

# Was ein Lauf der Datei gebracht hat: ihr neuer Status, oder eine neuere Fassung war schneller
type Ausgang = Literal["geprueft", "quarantaene", "abgebrochen"]
type Verlauf = Ausgang | Literal["ueberholt"]


@dataclass
class Lauf:
    """Was ein Lauf über mehrere Dateien ergeben hat."""

    geprueft: list[int] = field(default_factory=list)
    quarantaene: dict[int, str] = field(default_factory=dict)  # Datei -> Grund
    ueberholt: list[int] = field(default_factory=list)
    fehler: dict[int, str] = field(default_factory=dict)


def _gueltige_fassung(sitzung: Session, datei_id: int) -> Fassung | None:
    return sitzung.scalars(
        select(Fassung).where(Fassung.datei_id == datei_id).order_by(Fassung.nummer.desc()).limit(1)
    ).one_or_none()


def _setze_status(
    sitzung: Session, datei: Datei, status: Status, grund: str, jetzt: datetime
) -> None:
    sitzung.add(
        Ereignis(
            datei_id=datei.id,
            zeit=jetzt,
            status_alt=datei.status,
            status_neu=status,
            grund=grund,
            wer=WER,
        )
    )
    datei.status = status
    datei.quarantaene_grund = grund if status == "quarantaene" else None


def _halte_fest(
    sitzung: Session,
    datei: Datei,
    befund: Untersuchung | Quarantaene,
    abgebrochen: bool,
    fassung: int,
    version: str,
    jetzt: datetime,
) -> tuple[Untersuchung | Quarantaene, Ausgang]:
    """Schreibt das Ergebnis der Untersuchung in der Transaktion des Aufrufers.

    Gibt den Befund zurück, wie er gilt, und den Status der Datei: Scheitert das Schreiben der
    Kennwerte, ist es eine Quarantäne beim Rechnen.
    """
    if abgebrochen:
        # Ein abgebrochener Lauf wird zugeordnet, soweit die Datei lesbar ist. Kennwerte
        # bekommt er nicht: Ein halber Lastzyklus würde den Verlauf verfälschen.
        if befund.stammdaten is not None:
            ordne_zu(sitzung, datei, befund.stammdaten)
        grund = "Als abgebrochen übergeben, keine Kennwerte"
        if isinstance(befund, Quarantaene):
            grund += f". {befund.grund}"
        if datei.status != "abgebrochen":
            _setze_status(sitzung, datei, "abgebrochen", grund, jetzt)
        return befund, "abgebrochen"
    if isinstance(befund, Untersuchung):
        versuch = ordne_zu(sitzung, datei, befund.stammdaten)
        try:
            kennwerte.schreibe(sitzung, datei, versuch, fassung, version, befund.kennwerte)
        except ValueError as fehler:
            befund = Quarantaene(str(fehler), befund.stammdaten, RECHNEN, befund.zeiten)
        else:
            if datei.status != "geprueft":
                _setze_status(sitzung, datei, "geprueft", f"Kennwerte mit Version {version}", jetzt)
            return befund, "geprueft"
    elif befund.stammdaten is not None:
        ordne_zu(sitzung, datei, befund.stammdaten)
    _setze_status(sitzung, datei, "quarantaene", befund.grund, jetzt)
    return befund, "quarantaene"


@dataclass
class _Fortschritt:
    """Wie weit ein Lauf kam, damit ein technischer Fehler den Schritt nennen kann."""

    lauf: int | None = None
    schritt: Schritt = LADEN

    def beginne(self, schritt: Schritt) -> None:
        self.schritt = schritt


def _jetzt() -> datetime:
    return datetime.now(UTC)


def _beende(
    sitzung: Session,
    fortschritt: _Fortschritt,
    ergebnis: Ergebnis,
    *,
    befund: Untersuchung | Quarantaene | None = None,
    geladen_am: datetime | None = None,
    grund: str | None = None,
) -> None:
    if fortschritt.lauf is None:
        return
    werte: dict[str, object] = {"beendet_am": _jetzt(), "ergebnis": ergebnis}
    if geladen_am is not None:
        werte["geladen_am"] = geladen_am
    if befund is not None:
        werte |= {
            "erkannt_am": befund.zeiten.erkannt_am,
            "vereinheitlicht_am": befund.zeiten.vereinheitlicht_am,
            "gerechnet_am": befund.zeiten.gerechnet_am,
        }
    if isinstance(befund, Quarantaene):
        werte |= {"schritt": befund.schritt, "grund": befund.grund}
    elif ergebnis == "fehler":
        werte |= {"schritt": fortschritt.schritt, "grund": grund}
    sitzung.execute(update(Lauf_).where(Lauf_.id == fortschritt.lauf).values(**werte))


def _verarbeite(
    zugriff: Zugriff,
    datei_id: int,
    version: str,
    jetzt: datetime,
    fortschritt: _Fortschritt,
) -> Verlauf:
    with zugriff.sitzungen.begin() as sitzung:
        datei = sitzung.get_one(Datei, datei_id)
        fassung = _gueltige_fassung(sitzung, datei_id)
        if fassung is None or datei.deleted:
            raise LookupError(f"Zur Datei {datei_id} liegt keine Fassung im Speicher")
        schluessel, nummer, kennung = datei.schluessel, fassung.nummer, fassung.speicher_fassung
        abgebrochen = fassung.abgebrochen
        pruefstand = sitzung.get_one(Pruefstand, datei.pruefstand_id).name
        werk = lade_regelwerk(sitzung)  # die Regeln, wie sie jetzt gelten
        lauf = Lauf_(datei_id=datei_id, fassung=nummer, version=version, begonnen_am=_jetzt())
        sitzung.add(lauf)
        sitzung.flush()
        fortschritt.lauf = lauf.id

    with tempfile.TemporaryDirectory(prefix="pruefdaten-") as ordner:
        pfad = Path(ordner) / "messdatei.tdms"
        zugriff.speicher.hole(schluessel, kennung, pfad)
        geladen_am = _jetzt()
        regeln_hier = werk.fuer(pruefstand)
        befund = untersuche(pfad, pruefstand, regeln_hier, schritt=fortschritt.beginne)
    fortschritt.schritt = SCHREIBEN
    herkunft: tuple[int | None, int | None] = (None, None)
    if befund.stammdaten is not None:  # das Messprogramm des Prüfstands ist erkannt
        regel = next(p for p in regeln_hier if p.name == befund.stammdaten.messprogramm)
        herkunft = werk.herkunft(regel.name, pruefstand)
        lege_vorgabe_ab(zugriff.speicher, pruefstand, regel)
    if isinstance(befund, Untersuchung):
        # Vor der Transaktion: Scheitert sie, bleibt nur eine Vorschau liegen, die der
        # nächste Versuch überschreibt.
        zugriff.speicher.schreibe(schluessel_vorschau(schluessel, nummer), befund.vorschau)

    with zugriff.sitzungen.begin() as sitzung:
        datei = sitzung.scalars(select(Datei).where(Datei.id == datei_id).with_for_update()).one()
        _merke_regel_und_aufbau(sitzung, fortschritt, datei_id, nummer, befund, herkunft)
        aktuell = _gueltige_fassung(sitzung, datei_id)
        if aktuell is None or aktuell.nummer != nummer:
            _beende(sitzung, fortschritt, UEBERHOLT, befund=befund, geladen_am=geladen_am)
            return UEBERHOLT
        befund, status = _halte_fest(sitzung, datei, befund, abgebrochen, nummer, version, jetzt)
        datei.fehler, datei.fehler_am, datei.fehlversuche = None, None, 0
        _beende(sitzung, fortschritt, status, befund=befund, geladen_am=geladen_am)
        return status


def _merke_regel_und_aufbau(
    sitzung: Session,
    fortschritt: _Fortschritt,
    datei_id: int,
    nummer: int,
    befund: Untersuchung | Quarantaene,
    herkunft: tuple[int | None, int | None],
) -> None:
    """Mit welcher Regel der Lauf las, und wie die Fassung aufgebaut ist."""
    regel_id, ausnahme_id = herkunft
    sitzung.execute(
        update(Lauf_)
        .where(Lauf_.id == fortschritt.lauf)
        .values(regel_id=regel_id, ausnahme_id=ausnahme_id)
    )
    if befund.struktur is not None:  # der Aufbau einer Fassung ändert sich nie
        sitzung.execute(
            update(Fassung)
            .where(Fassung.datei_id == datei_id, Fassung.nummer == nummer, Fassung.aufbau.is_(None))
            .values(aufbau=als_json(dataclasses.asdict(befund.struktur)))
        )


def verarbeite(
    zugriff: Zugriff,
    datei_id: int,
    *,
    version: str = VERSION,
    jetzt: datetime | None = None,
) -> Verlauf:
    """Verarbeitet die gültige Fassung der Datei. Gibt den neuen Status zurück.

    Ein technischer Fehler wird an der Datei vermerkt und dann weitergereicht: Wer den
    Lauf angestossen hat, entscheidet über die Wiederholung.
    """
    jetzt = jetzt or datetime.now(UTC)
    fortschritt = _Fortschritt()
    try:
        return _verarbeite(zugriff, datei_id, version, jetzt, fortschritt)
    except Exception as fehler:
        text = f"{type(fehler).__name__}: {fehler}"
        with zugriff.sitzungen.begin() as sitzung:
            sitzung.execute(
                update(Datei)
                .where(Datei.id == datei_id)
                .values(fehler=text, fehler_am=jetzt, fehlversuche=Datei.fehlversuche + 1)
            )
            _beende(sitzung, fortschritt, "fehler", grund=text)
        raise


@dataclass(frozen=True)
class Wartend:
    datei_id: int
    schluessel: str
    fassung: int
    anstoss: int  # Nummer des Ereignisses, das die Datei auf «eingegangen» gesetzt hat


def wartende(sitzungen: Sitzungen, *, ohne_fehlgeschlagene: bool = False) -> list[Wartend]:
    """Eingegangene Dateien mit dem, was einen Lauf eindeutig macht.

    Derselbe Anstoss für dieselbe Fassung ist derselbe Lauf. Eine Nachlieferung oder ein
    «erneut versuchen» ist ein neuer Anstoss.
    """
    fassung = select(func.max(Fassung.nummer)).where(Fassung.datei_id == Datei.id).scalar_subquery()
    anstoss = (
        select(func.max(Ereignis.id))
        .where(Ereignis.datei_id == Datei.id, Ereignis.status_neu == "eingegangen")
        .scalar_subquery()
    )
    abfrage = (
        select(Datei.id, Datei.schluessel, fassung, anstoss)
        .where(Datei.status == "eingegangen", ~Datei.deleted)
        .order_by(Datei.eingegangen_am, Datei.id)
    )
    if ohne_fehlgeschlagene:
        abfrage = abfrage.where(Datei.fehler.is_(None))
    with sitzungen() as sitzung:
        zeilen = sitzung.execute(abfrage).all()
    return [Wartend(z[0], z[1], z[2], z[3]) for z in zeilen if z[2] is not None]


def stosse_an(
    sitzungen: Sitzungen, datei_id: int, wer: Wer, grund: str = "Erneut angestossen"
) -> None:
    """Setzt die Datei auf «eingegangen», damit sie noch einmal verarbeitet wird."""
    with sitzungen.begin() as sitzung:
        datei = sitzung.scalars(select(Datei).where(Datei.id == datei_id).with_for_update()).one()
        sitzung.add(
            Ereignis(
                datei_id=datei.id,
                status_alt=datei.status,
                status_neu="eingegangen",
                grund=grund,
                wer=name_von(wer),
                wer_kennung=kennung_von(wer),
            )
        )
        datei.status = "eingegangen"
        datei.quarantaene_grund = None
        datei.fehler, datei.fehler_am = None, None


def stosse_quarantaene_an(sitzungen: Sitzungen, wer: Wer) -> list[int]:
    """Lässt jede Datei in der Quarantäne noch einmal verarbeiten, etwa nach einer neuen Regel."""
    with sitzungen() as sitzung:
        dateien = list(
            sitzung.scalars(
                select(Datei.id)
                .where(Datei.status == "quarantaene", ~Datei.deleted)
                .order_by(Datei.eingegangen_am, Datei.id)
            )
        )
    for datei_id in dateien:
        stosse_an(sitzungen, datei_id, wer, grund="Mit der ganzen Quarantäne neu angestossen")
    return dateien


def offene(sitzungen: Sitzungen, *, auch_quarantaene: bool = False) -> list[int]:
    """Dateien, die auf die Verarbeitung warten, die älteste zuerst."""
    status = ["eingegangen", "quarantaene"] if auch_quarantaene else ["eingegangen"]
    with sitzungen() as sitzung:
        return list(
            sitzung.scalars(
                select(Datei.id)
                .where(Datei.status.in_(status), ~Datei.deleted)
                .order_by(Datei.eingegangen_am, Datei.id)
            )
        )


def verarbeite_alle(zugriff: Zugriff, dateien: list[int], *, version: str = VERSION) -> Lauf:
    """Verarbeitet die Dateien nacheinander. Ein Fehler bei einer hält die anderen nicht auf."""
    lauf = Lauf()
    for datei_id in dateien:
        try:
            status = verarbeite(zugriff, datei_id, version=version)
        except Exception as fehler:
            lauf.fehler[datei_id] = f"{type(fehler).__name__}: {fehler}"
            continue
        if status == "geprueft":
            lauf.geprueft.append(datei_id)
        elif status == UEBERHOLT:
            lauf.ueberholt.append(datei_id)
        else:
            with zugriff.sitzungen() as sitzung:
                grund = sitzung.get_one(Datei, datei_id).quarantaene_grund
            lauf.quarantaene[datei_id] = grund or ""
    return lauf
