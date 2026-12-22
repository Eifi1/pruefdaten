"""Fassungen des Prüfberichts: erstellen, freigeben und finden, was fällig ist.

Eine neue Fassung entsteht als Entwurf. Die Fachverantwortung gibt sie frei, dann wird
derselbe Bericht noch einmal gesetzt, mit Namen und Zeit der Freigabe. Ändert sich danach,
worauf er beruht, kommt eine neue Fassung dazu. Freigegebene bleiben, wie sie sind.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Pruefbericht, Versuch
from pruefdaten_plattform import schluessel_pruefbericht
from pruefdaten_plattform.pruefbericht.anhang import als_csv
from pruefdaten_plattform.pruefbericht.daten import grundlagen, sammle
from pruefdaten_plattform.pruefbericht.setzen import VORLAGE, Angaben, als_pdf, als_tex
from pruefdaten_plattform.pruefbericht.vergleich import vergleiche
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.verbuchen import Sitzungen

DATEN, SATZ, ENTWURF, FREIGEGEBEN = "daten.json", "bericht.tex", "entwurf.pdf", "bericht.pdf"
# Trennt die Sperren dieses Moduls von anderen in derselben Datenbank
_SPERRE = 20_017

type Setzen = Callable[[str, Angaben, Mapping[str, bytes]], bytes]


class NichtFreizugeben(Exception):
    """Diese Fassung lässt sich nicht (mehr) freigeben."""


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


def pdf_schluessel(b: Pruefbericht) -> str:
    """Wo das PDF liegt: der freigegebene Bericht, sonst der Entwurf."""
    return schluessel_pruefbericht(
        b.versuch_id, b.nummer, FREIGEGEBEN if b.freigegeben_am else ENTWURF
    )


def _sperre(sitzung: Session, versuch_id: int) -> None:
    """Je Versuch arbeitet nur einer an seinen Prüfberichten, bis die Transaktion endet.

    Eine eigene Sperre statt einer auf der Zeile des Versuchs: Das Setzen dauert Sekunden,
    und so lange soll keine Verarbeitung warten.
    """
    sitzung.execute(select(func.pg_advisory_xact_lock(_SPERRE, versuch_id)))


def _juengste(sitzung: Session, versuch_id: int) -> Pruefbericht | None:
    return sitzung.scalars(
        select(Pruefbericht)
        .where(Pruefbericht.versuch_id == versuch_id)
        .order_by(Pruefbericht.nummer.desc())
        .limit(1)
    ).one_or_none()


def _aenderungen(
    sitzung: Session, speicher: Speicher, versuch_id: int, inhalt: dict[str, Any]
) -> dict[str, Any] | None:
    """Der Vergleich mit der letzten freigegebenen Fassung, None ohne eine solche."""
    frei = sitzung.scalars(
        select(Pruefbericht)
        .where(Pruefbericht.versuch_id == versuch_id, Pruefbericht.freigegeben_am.is_not(None))
        .order_by(Pruefbericht.nummer.desc())
        .limit(1)
    ).one_or_none()
    if frei is None or frei.freigegeben_am is None:
        return None
    schluessel = schluessel_pruefbericht(versuch_id, frei.nummer, DATEN)
    roh = speicher.lies(schluessel)
    if roh is None:
        # Ohne den Vergleich sähe der Entwurf aus wie der erste, das wäre irreführend
        raise DatenFehlen(f"Die Daten der freigegebenen Fassung fehlen: {schluessel}")
    return asdict(
        vergleiche(
            json.loads(roh),
            inhalt,
            nummer=frei.nummer,
            freigegeben_am=frei.freigegeben_am.isoformat(),
            freigegeben_von=frei.freigegeben_von or "",
        )
    )


def erstelle(
    sitzungen: Sitzungen,
    speicher: Speicher,
    versuch_id: int,
    wer: str,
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
    with sitzungen.begin() as sitzung:
        _sperre(sitzung, versuch_id)
        daten = sammle(sitzungen, versuch_id)
        bisher = _juengste(sitzung, versuch_id)
        if bisher and (bisher.grundlage, bisher.vorlage) == (daten.grundlage, VORLAGE):
            return Erstellt(bisher.id, bisher.nummer, neu=False)
        nummer = bisher.nummer + 1 if bisher else 1
        inhalt = daten.als_json()
        inhalt["aenderungen"] = _aenderungen(sitzung, speicher, versuch_id, inhalt)
        tex = als_tex(inhalt, [(t.datei, t.inhalt) for t in daten.tabellen])
        anhang = {t.datei: als_csv(t) for t in daten.tabellen}
        name = str(daten.stammdaten["versuch"])
        pdf = setze(tex, Angaben(name, nummer, jetzt, wer), anhang)
        # Erst der Speicher, dann die Buchführung: Was dort steht, gibt es auch
        for teil, was in (
            (DATEN, json.dumps(inhalt, ensure_ascii=False, indent=1).encode()),
            (SATZ, tex.encode()),
            *anhang.items(),
            (ENTWURF, pdf),
        ):
            speicher.schreibe(schluessel_pruefbericht(versuch_id, nummer, teil), was)
        eintrag = Pruefbericht(
            versuch_id=versuch_id,
            nummer=nummer,
            grundlage=daten.grundlage,
            vorlage=VORLAGE,
            erstellt_am=jetzt,
            erstellt_von=wer,
        )
        sitzung.add(eintrag)
        sitzung.flush()
        return Erstellt(eintrag.id, nummer, neu=True)


def _anhang(speicher: Speicher, versuch_id: int, nummer: int) -> dict[str, bytes]:
    """Die CSV des Entwurfs. Fehlt eine, scheitert der Satz, denn das TeX nennt sie."""
    anhang = {}
    for schluessel in speicher.schluessel(schluessel_pruefbericht(versuch_id, nummer, "")):
        if schluessel.endswith(".csv") and (inhalt := speicher.lies(schluessel)) is not None:
            anhang[schluessel.rpartition("/")[2]] = inhalt
    return anhang


def gib_frei(
    sitzungen: Sitzungen,
    speicher: Speicher,
    bericht_id: int,
    wer: str,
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
        versuch_id = sitzung.scalars(
            select(Pruefbericht.versuch_id).where(Pruefbericht.id == bericht_id)
        ).one_or_none()
        if versuch_id is None:
            raise LookupError(f"Den Prüfbericht {bericht_id} gibt es nicht")
        _sperre(sitzung, versuch_id)
        bericht = sitzung.get_one(Pruefbericht, bericht_id)
        if bericht.freigegeben_am is not None:
            raise NichtFreizugeben(f"Fassung {bericht.nummer} ist schon freigegeben")
        juengste = _juengste(sitzung, versuch_id)
        if juengste is not None and juengste.id != bericht_id:
            raise NichtFreizugeben(f"Es gibt schon Fassung {juengste.nummer}")
        if grundlagen(sitzung, versuch_id)[versuch_id].pruefsumme != bericht.grundlage:
            raise NichtFreizugeben(
                "Seit diesem Entwurf haben sich Daten geändert. Bitte zuerst eine neue Fassung "
                "erstellen"
            )
        tex = speicher.lies(schluessel_pruefbericht(versuch_id, bericht.nummer, SATZ))
        if tex is None:
            raise NichtFreizugeben("Die Satzvorlage dieses Entwurfs fehlt im Speicher")
        pdf = setze(
            tex.decode(),
            Angaben(
                versuch=sitzung.get_one(Versuch, versuch_id).name,
                nummer=bericht.nummer,
                erstellt_am=bericht.erstellt_am,
                erstellt_von=bericht.erstellt_von,
                freigegeben_am=jetzt,
                freigegeben_von=wer,
                bemerkung=bemerkung,
            ),
            _anhang(speicher, versuch_id, bericht.nummer),
        )
        speicher.schreibe(schluessel_pruefbericht(versuch_id, bericht.nummer, FREIGEGEBEN), pdf)
        bericht.freigegeben_am = jetzt
        bericht.freigegeben_von = wer
        bericht.bemerkung = bemerkung
        bericht.sha256 = hashlib.sha256(pdf).hexdigest()


def faellige(sitzungen: Sitzungen) -> list[Faellig]:
    """Fertige Dauerläufe, deren jüngster Prüfbericht nicht den heutigen Stand zeigt.

    Eine neue Vorlage allein macht keinen Bericht fällig: Sonst entstünde nach jeder
    Änderung am Aussehen zu jedem alten Lauf eine neue Fassung.
    """
    with sitzungen() as sitzung:
        juengste = {
            b.versuch_id: b
            for b in sitzung.scalars(select(Pruefbericht).order_by(Pruefbericht.nummer))
        }
        offen = []
        for versuch_id, grundlage in sorted(grundlagen(sitzung).items()):
            if not grundlage.fertig:
                continue
            bisher = juengste.get(versuch_id)
            summe = grundlage.pruefsumme
            if bisher is None or bisher.grundlage != summe:
                offen.append(Faellig(versuch_id, bisher.nummer + 1 if bisher else 1, summe))
        return offen
