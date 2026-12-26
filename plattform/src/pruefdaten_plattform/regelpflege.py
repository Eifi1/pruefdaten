"""Regeln ändern: vorschlagen, an den letzten Dateien ansehen, freigeben.

Ein Vorschlag wird beim Speichern geprüft, damit nichts Unlesbares freigegeben werden kann.
Die Vorschau liest den Aufbau, den jede Fassung bei ihrer Untersuchung festgehalten hat, und
zeigt je Datei, wie die geltende und wie die vorgeschlagene Regel sie lesen. Mit der Freigabe
löst der Vorschlag die bisherige Fassung ab, und die betroffenen Dateien werden neu
untersucht, auch die in der Quarantäne: Vielleicht erkennt die neue Regel sie.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Fassung, Pruefstand, Regel
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_fachlogik.verzeichnis import NACH_SIGNAL
from pruefdaten_plattform import regeln
from pruefdaten_plattform.einheiten import UMRECHNUNG
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von, rolle_von
from pruefdaten_plattform.regeln import Kanal, Lesart, Programm, Regelwerk, lies_aufbau
from pruefdaten_plattform.regelwerk import (
    FREIGEGEBEN,
    ausnahme_aus,
    lade_regelwerk,
    programm_aus,
)
from pruefdaten_plattform.verarbeiten import stosse_an

VORSCHLAG: Final = "vorschlag"
ABGELOEST: Final = "abgeloest"
VERWORFEN: Final = "verworfen"
NOETIGE_STAMMDATEN = ("pruefstand", "versuch_id")  # ohne sie geht jede Datei in die Quarantäne


class Ungueltig(ValueError):
    """Ein Vorschlag, der so nicht gelten kann. gruende sagt, woran es liegt."""

    def __init__(self, gruende: list[str]) -> None:
        super().__init__("; ".join(gruende))
        self.gruende = gruende


# --- Prüfen -------------------------------------------------------------------------------


def _einheit_passt(signal: str, einheit: str) -> str | None:
    kanal = NACH_SIGNAL.get(signal)
    if kanal is None:
        return f"Für «{signal}» gibt es keine Einheiten"
    if einheit not in UMRECHNUNG.get(kanal.messgroesse, {}):
        bekannt = ", ".join(UMRECHNUNG.get(kanal.messgroesse, {})) or "keine"
        return f"{kanal.messgroesse} kennt die Einheit «{einheit}» nicht (bekannt: {bekannt})"
    return None


def _pruefe_zuordnung(p: Programm) -> list[str]:
    """Was für jede Regel gilt, ob Grundregel oder mit Ausnahme angewendet."""
    gruende = [
        f"Unbekanntes Signal «{s}» für den Kanal «{k}»"
        for k, s in p.kanaele.items()
        if s not in regeln.SIGNALE
    ]
    je_signal: dict[str, list[str]] = {}
    for kanal, signal in p.kanaele.items():
        je_signal.setdefault(signal, []).append(kanal)
    gruende += [
        f"Das Signal «{s}» ist mehreren Kanälen zugeordnet: {', '.join(sorted(k))}"
        for s, k in je_signal.items()
        if len(k) > 1
    ]
    if not p.pflicht:
        gruende.append("Es braucht mindestens einen Pflichtkanal, sonst passt jede Datei")
    gruende += [
        f"Der Pflichtkanal «{k}» ist keinem Signal zugeordnet"
        for k in sorted(p.pflicht - p.kanaele.keys())
    ]
    gruende += [
        f"Der Kanal «{k}» ist zugeordnet und zugleich «nicht verwenden»"
        for k in sorted(p.ohne & p.kanaele.keys())
    ]
    for kanal, einheit in sorted(p.feste_einheiten.items()):
        if kanal not in p.kanaele:
            gruende.append(f"Feste Einheit für «{kanal}», der keinem Signal zugeordnet ist")
        elif (grund := _einheit_passt(p.kanaele[kanal], einheit)) is not None:
            gruende.append(grund)
    if "zeit" not in p.kanaele.values() and "kraft_ist" not in p.kanaele.values():
        gruende.append("Ohne Zeitkanal braucht es den Kraftkanal: An ihm steht die Zeitachse")
    elif "zeit" not in p.kanaele.values() and p.pflicht:
        gruende += [
            f"Ohne Zeitkanal muss der Kraftkanal «{k}» ein Pflichtkanal sein: An ihm steht die "
            "Zeitachse"
            for k, s in p.kanaele.items()
            if s == "kraft_ist" and k not in p.pflicht
        ]
    return gruende


def pruefe_grundregel(name: str, inhalt: dict[str, Any], werk: Regelwerk) -> Programm:
    """Die Regel, oder Ungueltig mit allen Gründen."""
    try:
        p = programm_aus(name, inhalt)
    except (KeyError, AttributeError, TypeError) as fehler:
        raise Ungueltig([f"Der Vorschlag ist unvollständig ({fehler})"]) from fehler
    gruende = []
    if not name.strip() or len(name) > 80:
        gruende.append("Der Name des Messprogramms fehlt oder ist zu lang")
    if not p.gruppe.strip():
        gruende.append("Die Gruppe in der Datei fehlt")
    gruende += _pruefe_zuordnung(p)
    gruende += [
        f"Im Dateikopf fehlt die Angabe für «{z}»"
        for z in NOETIGE_STAMMDATEN
        if not p.stammdaten.get(z)
    ]
    gruende += [f"Unbekannte Stammdaten «{z}»" for z in p.stammdaten if z not in regeln.STAMMDATEN]
    gruende += [
        f"«{andere.name}» erkennt Dateien genauso (Gruppe und Pflichtkanäle gleich)"
        for andere in werk.programme
        if andere.name != name and andere.gruppe == p.gruppe and andere.pflicht == p.pflicht
    ]
    if gruende:
        raise Ungueltig(gruende)
    return p


def pruefe_ausnahme(
    messprogramm: str, pruefstand: str, inhalt: dict[str, Any], werk: Regelwerk
) -> regeln.Ausnahme:
    grund_regel = next((p for p in werk.programme if p.name == messprogramm), None)
    if grund_regel is None:
        raise Ungueltig([f"Zum Messprogramm «{messprogramm}» gilt keine Regel"])
    a = ausnahme_aus(inhalt)
    gruende = []
    if not pruefstand.strip() or len(pruefstand) > 40:
        gruende.append("Der Prüfstand fehlt oder ist zu lang")
    if not (a.kanaele or a.ohne or a.feste_einheiten):
        gruende.append("Die Ausnahme ändert nichts")
    gruende += [
        f"Der Pflichtkanal «{k}» lässt sich an einem Prüfstand nicht weglassen"
        for k in sorted(a.ohne & grund_regel.pflicht)
    ]
    gruende += _pruefe_zuordnung(a.angewendet(grund_regel))
    if gruende:
        raise Ungueltig(gruende)
    return a


# --- Vorschlagen, freigeben, verwerfen -------------------------------------------------------


def _schluessel(r: Regel) -> tuple[str, str | None]:
    return r.messprogramm, r.pruefstand


def _mit(werk: Regelwerk, messprogramm: str, pruefstand: str | None, inhalt: Any) -> Regelwerk:
    """Das Regelwerk, wie es mit dem Vorschlag gälte."""
    if pruefstand is None:
        neu = programm_aus(messprogramm, inhalt)
        programme = (*(p for p in werk.programme if p.name != messprogramm), neu)
        return replace(werk, programme=programme)
    return replace(
        werk, ausnahmen={**werk.ausnahmen, (messprogramm, pruefstand): ausnahme_aus(inhalt)}
    )


def _pruefe(sitzung: Session, messprogramm: str, pruefstand: str | None, inhalt: Any) -> None:
    werk = lade_regelwerk(sitzung)
    if pruefstand is None:
        pruefe_grundregel(messprogramm, inhalt, werk)
    else:
        pruefe_ausnahme(messprogramm, pruefstand, inhalt, werk)


def schlage_vor(
    sitzungen: Sitzungen,
    *,
    messprogramm: str,
    pruefstand: str | None,
    inhalt: dict[str, Any],
    wer: Wer,
    bemerkung: str | None = None,
) -> int:
    """Legt einen Vorschlag als neue Fassung an. Ein offener für dieselbe Regel wird verworfen."""
    with sitzungen.begin() as sitzung:
        _pruefe(sitzung, messprogramm, pruefstand, inhalt)
        gleich = (
            Regel.messprogramm == messprogramm,
            Regel.pruefstand.is_(None) if pruefstand is None else Regel.pruefstand == pruefstand,
        )
        sitzung.execute(
            update(Regel).where(*gleich, Regel.stand == VORSCHLAG).values(stand=VERWORFEN)
        )
        letzte = sitzung.scalar(select(func.max(Regel.fassung)).where(*gleich)) or 0
        regel = Regel(
            messprogramm=messprogramm,
            pruefstand=pruefstand,
            fassung=letzte + 1,
            inhalt=inhalt,
            stand=VORSCHLAG,
            vorgeschlagen_von=name_von(wer),
            vorgeschlagen_kennung=kennung_von(wer),
            bemerkung=bemerkung,
        )
        sitzung.add(regel)
        sitzung.flush()
        return regel.id


def verwirf(sitzungen: Sitzungen, regel_id: int) -> None:
    with sitzungen.begin() as sitzung:
        regel = sitzung.get_one(Regel, regel_id, with_for_update=True)
        if regel.stand != VORSCHLAG:
            raise LookupError(f"Fassung {regel.fassung} ist kein offener Vorschlag")
        regel.stand = VERWORFEN


@dataclass(frozen=True)
class Freigegeben:
    regel_id: int
    fassung: int
    angestossen: list[int]  # Dateien, die neu untersucht werden


def _betroffen(sitzung: Session, messprogramm: str, pruefstand: str | None) -> list[int]:
    """Dateien, die eine geänderte Regel anders lesen könnte: die der Prüfstände mit diesem
    Programm und alle in der Quarantäne. Bei einer Ausnahme nur die ihres Prüfstands."""
    abfrage = (
        select(Datei.id)
        .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
        .where(~Datei.deleted)
        .where(or_(Datei.status == "quarantaene", Pruefstand.messprogramm == messprogramm))
        .order_by(Datei.eingegangen_am, Datei.id)
    )
    if pruefstand is not None:
        abfrage = abfrage.where(Pruefstand.name == pruefstand)
    return list(sitzung.scalars(abfrage))


def gib_frei(
    sitzungen: Sitzungen, regel_id: int, wer: Wer, bemerkung: str | None = None
) -> Freigegeben:
    with sitzungen.begin() as sitzung:
        regel = sitzung.get_one(Regel, regel_id, with_for_update=True)
        if regel.stand != VORSCHLAG:
            raise LookupError(f"Fassung {regel.fassung} ist kein offener Vorschlag")
        # Seit dem Vorschlag kann sich anderes geändert haben: noch einmal prüfen
        _pruefe(sitzung, regel.messprogramm, regel.pruefstand, regel.inhalt)
        programm, pruefstand = _schluessel(regel)
        sitzung.execute(
            update(Regel)
            .where(
                Regel.messprogramm == programm,
                Regel.pruefstand.is_(None)
                if pruefstand is None
                else Regel.pruefstand == pruefstand,
                Regel.stand == FREIGEGEBEN,
            )
            .values(stand=ABGELOEST)
        )
        sitzung.flush()  # erst abgelöst, dann freigegeben: Es gilt immer höchstens eine
        regel.stand = FREIGEGEBEN
        regel.freigegeben_von, regel.freigegeben_am = name_von(wer), datetime.now(UTC)
        regel.freigegeben_kennung, regel.freigegeben_rolle = kennung_von(wer), rolle_von(wer)
        if bemerkung:
            regel.bemerkung = bemerkung
        betroffen = _betroffen(sitzung, programm, pruefstand)
        name = f"{programm}{f' an {pruefstand}' if pruefstand else ''}, Fassung {regel.fassung}"
    for datei_id in betroffen:
        stosse_an(sitzungen, datei_id, wer, grund=f"Neue Regel: {name}")
    return Freigegeben(regel_id, regel.fassung, betroffen)


# --- Vorschau ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Gelesen:
    datei_id: int
    schluessel: str
    pruefstand: str
    vorher: Lesart
    nachher: Lesart

    @property
    def aendert(self) -> bool:
        return self.vorher != self.nachher


@dataclass(frozen=True)
class Vorschau:
    dateien: list[Gelesen] = field(default_factory=list)
    ohne_aufbau: int = 0  # betroffen, aber noch ohne festgehaltenen Aufbau


def _aufbau(f: Fassung) -> tuple[dict[str, Any], list[Kanal]] | None:
    if not f.aufbau or f.aufbau.get("nicht_lesbar"):
        return None
    return dict(f.aufbau.get("eigenschaften", {})), list(f.aufbau.get("kanaele", []))


def vorschau(sitzungen: Sitzungen, regel_id: int, anzahl: int = 20) -> Vorschau:
    """Die jüngsten betroffenen Dateien, gelesen mit der geltenden und der neuen Regel."""
    with sitzungen() as sitzung:
        regel = sitzung.get_one(Regel, regel_id)
        werk = lade_regelwerk(sitzung)
        neu = _mit(werk, regel.messprogramm, regel.pruefstand, regel.inhalt)
        betroffen = _betroffen(sitzung, regel.messprogramm, regel.pruefstand)
        gueltig = (
            select(Datei.id, Datei.schluessel, Pruefstand.name, Fassung)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .join(Fassung, Fassung.datei_id == Datei.id)
            .where(Datei.id.in_(betroffen))
            .where(
                Fassung.nummer
                == select(func.max(Fassung.nummer))
                .where(Fassung.datei_id == Datei.id)
                .correlate(Datei)
                .scalar_subquery()
            )
            .order_by(Datei.eingegangen_am.desc(), Datei.id.desc())
        )
        gelesen: list[Gelesen] = []
        ohne = 0
        for datei_id, schluessel, pruefstand, fassung in sitzung.execute(gueltig):
            aufbau = _aufbau(fassung)
            if aufbau is None:
                ohne += 1
                continue
            if len(gelesen) < anzahl:
                eig, kanaele = aufbau
                gelesen.append(
                    Gelesen(
                        datei_id,
                        schluessel,
                        pruefstand,
                        lies_aufbau(eig, kanaele, werk.fuer(pruefstand)),
                        lies_aufbau(eig, kanaele, neu.fuer(pruefstand)),
                    )
                )
        return Vorschau(gelesen, ohne)


# --- Kanäle ohne Zuordnung --------------------------------------------------------------------


@dataclass(frozen=True)
class Fund:
    """Ein Kanal, den keine Regel kennt, oder eine Gruppe, zu der es keine Regel gibt."""

    messprogramm: str | None  # None: Die Datei passt auf keine Regel
    gruppe: str
    kanal: str | None  # None: die ganze Gruppe
    pruefstaende: list[str]
    dateien: int
    kanaele: list[str] = field(default_factory=list)  # bei einer Gruppe: was darin steht


def ohne_zuordnung(sitzung: Session, anzahl: int = 200) -> list[Fund]:
    """Was in den jüngsten Dateien keiner Regel bekannt ist."""
    werk = lade_regelwerk(sitzung)
    zeilen = sitzung.execute(
        select(Pruefstand.name, Fassung)
        .join(Datei, Datei.id == Fassung.datei_id)
        .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
        .where(~Datei.deleted, Fassung.aufbau.is_not(None))
        .order_by(Fassung.eingegangen_am.desc())
        .limit(anzahl)
    )
    gesammelt: dict[tuple[str | None, str, str | None], tuple[set[str], int, set[str]]] = {}
    for pruefstand, fassung in zeilen:
        aufbau = _aufbau(fassung)
        if aufbau is None:
            continue
        eig, kanaele = aufbau
        lesart = lies_aufbau(eig, kanaele, werk.fuer(pruefstand))
        schluessel: list[tuple[str | None, str, str | None]]
        if lesart.programm is not None:
            gruppe = next(p.gruppe for p in werk.programme if p.name == lesart.programm)
            schluessel = [(lesart.programm, gruppe, k) for k in lesart.ohne_zuordnung]
            inhalt: dict[str, set[str]] = {}
        else:
            inhalt = {}
            for k in kanaele:
                inhalt.setdefault(k["gruppe"], set()).add(k["kanal"])
            schluessel = [(None, g, None) for g in inhalt]
        for s in schluessel:
            staende, zahl, namen = gesammelt.get(s, (set(), 0, set()))
            gesammelt[s] = (staende | {pruefstand}, zahl + 1, namen | inhalt.get(s[1], set()))
    return [
        Fund(programm, gruppe, kanal, sorted(staende), zahl, sorted(namen))
        for (programm, gruppe, kanal), (staende, zahl, namen) in sorted(
            gesammelt.items(), key=lambda e: (e[0][0] or "", e[0][1], e[0][2] or "")
        )
    ]
