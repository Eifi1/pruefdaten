"""Fassungen der Berichte: erstellen, freigeben und finden, was fällig ist.

Es gibt zwei Reihen von Fassungen: den Prüfbericht zu einem Dauerlauf und den Bericht zu
einem abgelegten Vergleich. Für beide gelten dieselben Regeln.

Eine neue Fassung entsteht als Entwurf. Die Fachverantwortung gibt sie frei, dann wird
derselbe Bericht noch einmal gesetzt, mit Namen und Zeit der Freigabe. Ändert sich danach,
worauf er beruht, kommt eine neue Fassung dazu. Freigegebene bleiben, wie sie sind.

Ein Vergleich lässt sich erst ablegen, wenn zu jedem Lauf der heutige Prüfbericht freigegeben
ist: Sonst stünden darin Zahlen, die einzeln niemand freigegeben hat.
"""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht, Vergleich, Vergleichslauf, Versuch
from pruefdaten_plattform import schluessel_pruefbericht, schluessel_vergleichsbericht
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von, rolle_von
from pruefdaten_plattform.pruefbericht.anhang import als_csv
from pruefdaten_plattform.pruefbericht.daten import sammle
from pruefdaten_plattform.pruefbericht.grundlage import grundlagen
from pruefdaten_plattform.pruefbericht.laufvergleich import (
    VORLAGE as VORLAGE_VERGLEICH,
)
from pruefdaten_plattform.pruefbericht.laufvergleich import (
    Vergleichsangaben,
    anhang,
    fehlende_freigabe,
    grundlage_des_vergleichs,
    inhalt_des_vergleichs,
    kennung,
    pruefe_auswahl,
    sammle_laeufe,
    seit_der_letzten,
    stand_des_pruefberichts,
)
from pruefdaten_plattform.pruefbericht.laufvergleich import als_tex as vergleich_als_tex
from pruefdaten_plattform.pruefbericht.setzen import VORLAGE, Angaben, als_pdf, als_tex
from pruefdaten_plattform.pruefbericht.vergleich import vergleiche
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.verbuchen import Sitzungen

DATEN, SATZ, ENTWURF, FREIGEGEBEN = "daten.json", "bericht.tex", "entwurf.pdf", "bericht.pdf"
# Trennen die Sperren dieses Moduls von anderen in derselben Datenbank
_SPERRE = {"versuch": 20_017, "vergleich": 20_018}

# Setzt TeX und Angaben (Angaben oder Vergleichsangaben) mit dem Anhang als PDF
type Setzen = Callable[[str, Any, Mapping[str, bytes]], bytes]


class NichtFreizugeben(Exception):
    """Diese Fassung lässt sich nicht (mehr) freigeben."""


class NichtAbzulegen(Exception):
    """Zu einem Lauf des Vergleichs fehlt der freigegebene Prüfbericht."""


class DatenFehlen(Exception):
    """Die abgelegten Daten der freigegebenen Fassung fehlen, ein Vergleich geht nicht."""


@dataclass(frozen=True)
class Erstellt:
    id: int
    nummer: int
    neu: bool  # False: Die jüngste Fassung zeigt schon den heutigen Stand


@dataclass(frozen=True)
class Faellig:
    versuch_id: int
    nummer: int  # die Fassung, die entstehen soll
    grundlage: str


@dataclass(frozen=True)
class Abgelegt:
    vergleich_id: int
    neu: bool  # False: Der Vergleich liegt schon mit dem heutigen Stand da


@dataclass(frozen=True)
class Reihe:
    """Wozu Fassungen gehören: zu einem Dauerlauf oder zu einem abgelegten Vergleich."""

    art: Literal["versuch", "vergleich"]
    id: int

    @property
    def gehoert_dazu(self) -> ColumnElement[bool]:
        if self.art == "versuch":
            return Pruefbericht.versuch_id == self.id
        return Pruefbericht.vergleich_id == self.id

    def schluessel(self, nummer: int, teil: str) -> str:
        form = schluessel_pruefbericht if self.art == "versuch" else schluessel_vergleichsbericht
        return form(self.id, nummer, teil)


def reihe_von(b: Pruefbericht) -> Reihe:
    if b.versuch_id is not None:
        return Reihe("versuch", b.versuch_id)
    assert b.vergleich_id is not None, "das sichert die Datenbank zu"
    return Reihe("vergleich", b.vergleich_id)


def pdf_schluessel(b: Pruefbericht) -> str:
    """Wo das PDF liegt: der freigegebene Bericht, sonst der Entwurf."""
    return reihe_von(b).schluessel(b.nummer, FREIGEGEBEN if b.freigegeben_am else ENTWURF)


def _sperre(sitzung: Session, reihe: Reihe) -> None:
    """Je Reihe arbeitet nur einer an den Fassungen, bis die Transaktion endet.

    Eine eigene Sperre statt einer auf der Zeile des Versuchs: Das Setzen dauert Sekunden,
    und so lange soll keine Verarbeitung warten.
    """
    sitzung.execute(select(func.pg_advisory_xact_lock(_SPERRE[reihe.art], reihe.id)))


def _juengste(
    sitzung: Session, reihe: Reihe, *, nur_freigegebene: bool = False
) -> Pruefbericht | None:
    abfrage = select(Pruefbericht).where(reihe.gehoert_dazu)
    if nur_freigegebene:
        abfrage = abfrage.where(Pruefbericht.freigegeben_am.is_not(None))
    return sitzung.scalars(abfrage.order_by(Pruefbericht.nummer.desc()).limit(1)).one_or_none()


def _seit_der_letzten_freigabe(
    sitzung: Session,
    speicher: Speicher,
    reihe: Reihe,
    vergleichen: Callable[[dict[str, Any], int, str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    """Der Vergleich mit der letzten freigegebenen Fassung, None ohne eine solche."""
    frei = _juengste(sitzung, reihe, nur_freigegebene=True)
    if frei is None or frei.freigegeben_am is None:
        return None
    schluessel = reihe.schluessel(frei.nummer, DATEN)
    roh = speicher.lies(schluessel)
    if roh is None:
        # Ohne den Vergleich sähe der Entwurf aus wie der erste, das wäre irreführend
        raise DatenFehlen(f"Die Daten der freigegebenen Fassung fehlen: {schluessel}")
    return vergleichen(
        json.loads(roh), frei.nummer, frei.freigegeben_am.isoformat(), frei.freigegeben_von or ""
    )


@dataclass(frozen=True)
class _Entwurf:
    """Alles, was zu einer neuen Fassung gehört, ausser ihrer Nummer im Buch."""

    grundlage: str
    vorlage: str
    inhalt: dict[str, Any]
    tex: str
    anhang: Mapping[str, bytes]
    pdf: bytes


def _lege_ab(
    sitzung: Session,
    speicher: Speicher,
    reihe: Reihe,
    nummer: int,
    e: _Entwurf,
    wer: Wer,
    jetzt: datetime,
) -> Erstellt:
    # Erst der Speicher, dann die Buchführung: Was dort steht, gibt es auch
    for teil, was in (
        (DATEN, json.dumps(e.inhalt, ensure_ascii=False, indent=1).encode()),
        (SATZ, e.tex.encode()),
        *e.anhang.items(),
        (ENTWURF, e.pdf),
    ):
        speicher.schreibe(reihe.schluessel(nummer, teil), was)
    eintrag = Pruefbericht(
        versuch_id=reihe.id if reihe.art == "versuch" else None,
        vergleich_id=reihe.id if reihe.art == "vergleich" else None,
        nummer=nummer,
        grundlage=e.grundlage,
        vorlage=e.vorlage,
        erstellt_am=jetzt,
        erstellt_von=name_von(wer),
        erstellt_kennung=kennung_von(wer),
    )
    sitzung.add(eintrag)
    sitzung.flush()
    return Erstellt(eintrag.id, nummer, neu=True)


def erstelle(
    sitzungen: Sitzungen,
    speicher: Speicher,
    versuch_id: int,
    wer: Wer,
    *,
    jetzt: datetime | None = None,
    setze: Setzen = als_pdf,
) -> Erstellt:
    """Erstellt eine neue Fassung als Entwurf, wenn die jüngste nicht schon dasselbe zeigt.

    Darin steht auch, was sich seit der letzten freigegebenen Fassung geändert hat.

    LookupError ohne diesen Versuch, NichtsZuBerichten ohne Kennwerte, DatenFehlen, wenn der
    Vergleich nicht geht, SatzFehler, wenn LuaLaTeX scheitert. Dann entsteht keine Fassung.
    """
    jetzt = jetzt or datetime.now(UTC)
    reihe = Reihe("versuch", versuch_id)
    with sitzungen.begin() as sitzung:
        _sperre(sitzung, reihe)
        daten = sammle(sitzungen, versuch_id)
        bisher = _juengste(sitzung, reihe)
        if bisher and (bisher.grundlage, bisher.vorlage) == (daten.grundlage, VORLAGE):
            return Erstellt(bisher.id, bisher.nummer, neu=False)
        nummer = bisher.nummer + 1 if bisher else 1
        inhalt = daten.als_json()
        inhalt["aenderungen"] = _seit_der_letzten_freigabe(
            sitzung,
            speicher,
            reihe,
            lambda alt, nr, am, von: asdict(
                vergleiche(alt, inhalt, nummer=nr, freigegeben_am=am, freigegeben_von=von)
            ),
        )
        tex = als_tex(inhalt, [(t.datei, t.inhalt) for t in daten.tabellen])
        beigelegt = {t.datei: als_csv(t) for t in daten.tabellen}
        name = str(daten.stammdaten["versuch"])
        pdf = setze(tex, Angaben(name, nummer, jetzt, name_von(wer)), beigelegt)
        entwurf = _Entwurf(daten.grundlage, VORLAGE, inhalt, tex, beigelegt, pdf)
        return _lege_ab(sitzung, speicher, reihe, nummer, entwurf, wer, jetzt)


# --- Vergleiche --------------------------------------------------------------------------


def laeufe_des_vergleichs(sitzung: Session, vergleich_id: int) -> list[int]:
    """Die Nummern der Versuche, der Bezug zuerst. Leer, wenn es den Vergleich nicht gibt."""
    return list(
        sitzung.scalars(
            select(Vergleichslauf.versuch_id)
            .where(Vergleichslauf.vergleich_id == vergleich_id)
            .order_by(Vergleichslauf.stelle)
        )
    )


def _derselbe_vergleich(sitzung: Session, versuch_ids: Sequence[int]) -> int | None:
    """Der schon abgelegte Vergleich mit demselben Bezug und denselben weiteren Läufen."""
    je_vergleich: dict[int, list[int]] = {}
    for z in sitzung.scalars(select(Vergleichslauf).order_by(Vergleichslauf.stelle)):
        je_vergleich.setdefault(z.vergleich_id, []).append(z.versuch_id)
    return next(
        (
            vergleich
            for vergleich, laeufe in je_vergleich.items()
            if laeufe[0] == versuch_ids[0] and set(laeufe) == set(versuch_ids)
        ),
        None,
    )


def _neue_fassung(
    sitzungen: Sitzungen,
    sitzung: Session,
    speicher: Speicher,
    vergleich: Vergleich,
    wer: Wer,
    jetzt: datetime,
    setze: Setzen,
) -> Erstellt:
    reihe = Reihe("vergleich", vergleich.id)
    laeufe = sammle_laeufe(sitzungen, laeufe_des_vergleichs(sitzung, vergleich.id))
    for lauf in laeufe:
        if not lauf.freigegeben:
            raise NichtAbzulegen(fehlende_freigabe(lauf.name))
    grundlage = grundlage_des_vergleichs([lauf.daten.grundlage for lauf in laeufe])
    bisher = _juengste(sitzung, reihe)
    if bisher and (bisher.grundlage, bisher.vorlage) == (grundlage, VORLAGE_VERGLEICH):
        return Erstellt(bisher.id, bisher.nummer, neu=False)
    nummer = bisher.nummer + 1 if bisher else 1
    inhalt = inhalt_des_vergleichs(laeufe)
    inhalt["aenderungen"] = _seit_der_letzten_freigabe(
        sitzung,
        speicher,
        reihe,
        lambda alt, nr, am, von: asdict(seit_der_letzten(alt, inhalt, nr, am, von)),
    )
    tabellen = anhang(laeufe)
    tex = vergleich_als_tex(laeufe, tabellen, inhalt["aenderungen"])
    beigelegt = {t.datei: als_csv(t) for t in tabellen}
    angaben = Vergleichsangaben(
        laeufe=tuple(lauf.name for lauf in laeufe),
        erstellt_am=jetzt,
        erstellt_von=name_von(wer),
        kennung=kennung(vergleich.nummer),
        nummer=nummer,
    )
    pdf = setze(tex, angaben, beigelegt)
    entwurf = _Entwurf(grundlage, VORLAGE_VERGLEICH, inhalt, tex, beigelegt, pdf)
    return _lege_ab(sitzung, speicher, reihe, nummer, entwurf, wer, jetzt)


def lege_vergleich_ab(
    sitzungen: Sitzungen,
    speicher: Speicher,
    versuch_ids: Sequence[int],
    wer: Wer,
    *,
    jetzt: datetime | None = None,
    setze: Setzen = als_pdf,
) -> Abgelegt:
    """Legt einen Vergleich als Bericht ab, mit Fassung 1 als Entwurf.

    Gibt es ihn schon, mit demselben Bezug und denselben Läufen, bekommt er bei geänderten
    Daten eine neue Fassung. So hat ein Vergleich nie zwei Nummern.

    Unpassend bei unpassender Auswahl, NichtAbzulegen ohne freigegebenen Prüfbericht zu
    einem Lauf, sonst wie erstelle. Dann entsteht nichts, auch keine Nummer.
    """
    pruefe_auswahl(versuch_ids)
    jetzt = jetzt or datetime.now(UTC)
    with sitzungen.begin() as sitzung:
        # Eine Sperre für alle Vergleiche: Sie vergibt die Nummern und verhindert Doppelte
        _sperre(sitzung, Reihe("vergleich", 0))
        vorhanden = _derselbe_vergleich(sitzung, versuch_ids)
        if vorhanden is not None:
            vergleich = sitzung.get_one(Vergleich, vorhanden)
            _sperre(sitzung, Reihe("vergleich", vergleich.id))
        else:
            hoechste = sitzung.scalar(select(func.max(Vergleich.nummer))) or 0
            for versuch_id in versuch_ids:
                if sitzung.get(Versuch, versuch_id) is None:
                    raise LookupError(f"Den Versuch {versuch_id} gibt es nicht")
            vergleich = Vergleich(
                nummer=hoechste + 1,
                angelegt_am=jetzt,
                angelegt_von=name_von(wer),
                angelegt_kennung=kennung_von(wer),
            )
            sitzung.add(vergleich)
            sitzung.flush()
            sitzung.add_all(
                Vergleichslauf(vergleich_id=vergleich.id, stelle=i, versuch_id=v)
                for i, v in enumerate(versuch_ids)
            )
            sitzung.flush()
        fassung = _neue_fassung(sitzungen, sitzung, speicher, vergleich, wer, jetzt, setze)
        return Abgelegt(vergleich.id, fassung.neu)


def erstelle_zum_vergleich(
    sitzungen: Sitzungen,
    speicher: Speicher,
    vergleich_id: int,
    wer: Wer,
    *,
    jetzt: datetime | None = None,
    setze: Setzen = als_pdf,
) -> Erstellt:
    """Eine neue Fassung zu einem abgelegten Vergleich, wenn sie anders aussähe.

    LookupError ohne diesen Vergleich, sonst wie lege_vergleich_ab.
    """
    with sitzungen.begin() as sitzung:
        _sperre(sitzung, Reihe("vergleich", vergleich_id))
        vergleich = sitzung.get(Vergleich, vergleich_id)
        if vergleich is None:
            raise LookupError(f"Den Vergleich {vergleich_id} gibt es nicht")
        return _neue_fassung(
            sitzungen, sitzung, speicher, vergleich, wer, jetzt or datetime.now(UTC), setze
        )


# --- Freigeben ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Lage:
    """Worauf der Bericht zu einem Vergleich heute beruhte."""

    grundlage: str
    hindernis: str | None  # warum sich heute keine Fassung erstellen oder freigeben lässt
    fertig: bool  # alle Läufe sind zu Ende


def lage_des_vergleichs(sitzung: Session, versuch_ids: Sequence[int]) -> Lage:
    je_versuch = {v: grundlagen(sitzung, v)[v] for v in versuch_ids}
    hindernis = next(
        (
            fehlende_freigabe(str(g.stammdaten["versuch"]))
            for v, g in je_versuch.items()
            if not stand_des_pruefberichts(sitzung, v, g.pruefsumme).freigegeben
        ),
        None,
    )
    return Lage(
        grundlage=grundlage_des_vergleichs([g.pruefsumme for g in je_versuch.values()]),
        hindernis=hindernis,
        fertig=all(g.fertig for g in je_versuch.values()),
    )


def _angaben(
    sitzung: Session, b: Pruefbericht, jetzt: datetime, wer: Wer, bemerkung: str | None
) -> Angaben | Vergleichsangaben:
    """Die Angaben der Fassung, wie sie mit der Freigabe im PDF stehen."""
    if b.versuch_id is not None:
        return Angaben(
            versuch=sitzung.get_one(Versuch, b.versuch_id).name,
            nummer=b.nummer,
            erstellt_am=b.erstellt_am,
            erstellt_von=b.erstellt_von,
            freigegeben_am=jetzt,
            freigegeben_von=name_von(wer),
            bemerkung=bemerkung,
        )
    return Vergleichsangaben(
        laeufe=(),
        erstellt_am=b.erstellt_am,
        erstellt_von=b.erstellt_von,
        kennung=kennung(sitzung.get_one(Vergleich, b.vergleich_id).nummer),
        nummer=b.nummer,
        freigegeben_am=jetzt,
        freigegeben_von=name_von(wer),
        bemerkung=bemerkung,
    )


def _anhang(speicher: Speicher, reihe: Reihe, nummer: int) -> dict[str, bytes]:
    """Die CSV des Entwurfs. Fehlt eine, scheitert der Satz, denn das TeX nennt sie."""
    beigelegt = {}
    for schluessel in speicher.schluessel(reihe.schluessel(nummer, "")):
        if schluessel.endswith(".csv") and (inhalt := speicher.lies(schluessel)) is not None:
            beigelegt[schluessel.rpartition("/")[2]] = inhalt
    return beigelegt


def gib_frei(
    sitzungen: Sitzungen,
    speicher: Speicher,
    bericht_id: int,
    wer: Wer,
    bemerkung: str | None = None,
    *,
    jetzt: datetime | None = None,
    setze: Setzen = als_pdf,
) -> None:
    """Gibt die jüngste Fassung frei. Gesetzt wird genau das TeX des Entwurfs,
    mit denselben CSV im Anhang.

    LookupError ohne diesen Bericht, NichtFreizugeben, wenn er schon freigegeben ist oder
    nicht mehr dem heutigen Stand entspricht.
    """
    jetzt = jetzt or datetime.now(UTC)
    with sitzungen.begin() as sitzung:
        bericht = sitzung.get(Pruefbericht, bericht_id)
        if bericht is None:
            raise LookupError(f"Den Prüfbericht {bericht_id} gibt es nicht")
        reihe = reihe_von(bericht)
        _sperre(sitzung, reihe)
        sitzung.refresh(bericht)  # beim Warten auf die Sperre kann er freigegeben worden sein
        if bericht.freigegeben_am is not None:
            raise NichtFreizugeben(f"Fassung {bericht.nummer} ist schon freigegeben")
        juengste = _juengste(sitzung, reihe)
        if juengste is not None and juengste.id != bericht_id:
            raise NichtFreizugeben(f"Es gibt schon Fassung {juengste.nummer}")
        if reihe.art == "versuch":
            heute, hindernis = grundlagen(sitzung, reihe.id)[reihe.id].pruefsumme, None
        else:
            lage = lage_des_vergleichs(sitzung, laeufe_des_vergleichs(sitzung, reihe.id))
            heute, hindernis = lage.grundlage, lage.hindernis
        if hindernis:
            raise NichtFreizugeben(hindernis)
        if heute != bericht.grundlage:
            raise NichtFreizugeben(
                "Seit diesem Entwurf haben sich Daten geändert. Bitte zuerst eine neue Fassung "
                "erstellen"
            )
        tex = speicher.lies(reihe.schluessel(bericht.nummer, SATZ))
        if tex is None:
            raise NichtFreizugeben("Die Satzvorlage dieses Entwurfs fehlt im Speicher")
        pdf = setze(
            tex.decode(),
            _angaben(sitzung, bericht, jetzt, wer, bemerkung),
            _anhang(speicher, reihe, bericht.nummer),
        )
        speicher.schreibe(reihe.schluessel(bericht.nummer, FREIGEGEBEN), pdf)
        bericht.freigegeben_am = jetzt
        bericht.freigegeben_von = name_von(wer)
        bericht.freigegeben_kennung = kennung_von(wer)
        bericht.freigegeben_rolle = rolle_von(wer)
        bericht.bemerkung = bemerkung
        bericht.sha256 = hashlib.sha256(pdf).hexdigest()


# --- Fällige -----------------------------------------------------------------------------


def faellige(sitzungen: Sitzungen) -> list[Faellig]:
    """Fertige Dauerläufe, deren jüngster Prüfbericht nicht den heutigen Stand zeigt.

    Eine neue Vorlage allein macht keinen Bericht fällig: Sonst entstünde nach jeder
    Änderung am Aussehen zu jedem alten Lauf eine neue Fassung. Vergleiche entstehen nur
    von Hand.
    """
    with sitzungen() as sitzung:
        juengste = {
            b.versuch_id: b
            for b in sitzung.scalars(
                select(Pruefbericht)
                .where(Pruefbericht.versuch_id.is_not(None))
                .order_by(Pruefbericht.nummer)
            )
        }
        offen = []
        fertige = {v: g for v, g in grundlagen(sitzung).items() if g.fertig}
        for versuch_id, grundlage in sorted(fertige.items()):
            bisher = juengste.get(versuch_id)
            summe = grundlage.pruefsumme
            if bisher is None or bisher.grundlage != summe:
                offen.append(Faellig(versuch_id, bisher.nummer + 1 if bisher else 1, summe))
        return offen
