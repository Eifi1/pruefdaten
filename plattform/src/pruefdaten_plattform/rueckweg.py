"""Rückweg: Was der Übergabedienst über Abholen und Löschen berichtet, kommt in die Buchführung.

Ein Bericht liegt unter berichte/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Zeit>.json und nennt der
Reihe nach, was ein Durchlauf auf dem Messrechner getan hat:

  abgeholt    die Quittung einer Fassung, erkannt an Schlüssel und SHA-256
  geloescht   die Datei auf dem Messrechner, mit dem Grund: frist oder platzmangel
  wieder_da   eine gelöschte Datei liegt mit gleichem Inhalt wieder im Ordner

Der Eingang verbucht einen Bericht, sobald der Speicher ihn meldet. Der Abgleich holt nach,
was dabei verloren ging. Jeder Bericht wird einmal verbucht: Kommt er doppelt, zählt der
erste. Kommen zwei in falscher Reihenfolge, entscheidet die Zeit der Ereignisse.

Lässt sich ein Bericht nicht lesen, steht das in der Buchführung statt seiner Ereignisse. Er
gilt damit als verbucht: Ein kaputtes Objekt hält weder den Eingang noch den Abgleich auf.
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from pruefdaten_datenbank.modelle import Bericht, Datei, Fassung
from pruefdaten_plattform import BERICHTE
from pruefdaten_plattform.zugriff import Zugriff

log = logging.getLogger(__name__)

ABGEHOLT, GELOESCHT, WIEDER_DA = "abgeholt", "geloescht", "wieder_da"


@dataclass(frozen=True)
class Verbuchter:
    schluessel: str
    ereignisse: int
    unbekannt: int  # zu einer Fassung, die die Buchführung nicht kennt
    fehler: str | None = None  # warum er sich nicht lesen liess


@dataclass(frozen=True)
class _Ereignis:
    schluessel: str
    sha256: str
    art: str
    am: datetime
    grund: str | None


def _lies(roh: bytes) -> tuple[str, datetime, list[_Ereignis]]:
    """Prüfstand, Zeit und Ereignisse. ValueError, wenn etwas davon fehlt oder nicht passt."""
    try:
        inhalt = json.loads(roh)
        ereignisse = [
            _Ereignis(
                str(e["schluessel"]),
                str(e["sha256"]),
                str(e["art"]),
                datetime.fromisoformat(e["am"]),
                e.get("grund"),
            )
            for e in inhalt.get("ereignisse") or []
        ]
        return str(inhalt.get("pruefstand")), datetime.fromisoformat(inhalt["zeit"]), ereignisse
    except (AttributeError, KeyError, TypeError, ValueError) as fehler:
        raise ValueError(f"{type(fehler).__name__}: {fehler}") from fehler


def _wende_an(fassung: Fassung, art: str, am: datetime, grund: str | None) -> None:
    if art == ABGEHOLT:
        if fassung.abgeholt_am is None or am < fassung.abgeholt_am:
            fassung.abgeholt_am = am  # das erste Abholen zählt
    elif art == GELOESCHT:
        if fassung.lokal_geloescht_am is None or am > fassung.lokal_geloescht_am:
            fassung.lokal_geloescht_am, fassung.lokal_geloescht_grund = am, grund
    elif (
        art == WIEDER_DA
        and fassung.lokal_geloescht_am is not None
        and am > fassung.lokal_geloescht_am
    ):
        fassung.lokal_geloescht_am, fassung.lokal_geloescht_grund = None, None


def verbuche_bericht(zugriff: Zugriff, schluessel: str) -> Verbuchter | None:
    """Verbucht einen Bericht. None, wenn es ihn nicht gibt oder er schon verbucht ist."""
    with zugriff.sitzungen() as sitzung:
        if sitzung.scalar(select(Bericht.id).where(Bericht.schluessel == schluessel)):
            return None
    roh = zugriff.speicher.lies(schluessel)
    if roh is None:
        return None
    gescheitert: str | None = None
    try:
        pruefstand, zeit, ereignisse = _lies(roh)
    except ValueError as fehler:
        log.warning("Der Bericht %s lässt sich nicht lesen: %s", schluessel, fehler)
        gescheitert = str(fehler)
        pruefstand, zeit, ereignisse = schluessel.split("/")[1], datetime.now(UTC), []
    unbekannt = 0
    try:
        with zugriff.sitzungen.begin() as sitzung:
            for e in ereignisse:
                fassungen = sitzung.scalars(
                    select(Fassung)
                    .join(Datei, Datei.id == Fassung.datei_id)
                    .where(Datei.schluessel == e.schluessel, Fassung.sha256 == e.sha256)
                    .with_for_update()
                ).all()
                if not fassungen:
                    unbekannt += 1
                for fassung in fassungen:
                    _wende_an(fassung, e.art, e.am, e.grund)
            sitzung.add(
                Bericht(
                    schluessel=schluessel,
                    pruefstand=pruefstand,
                    zeit=zeit,
                    ereignisse=len(ereignisse),
                    unbekannt=unbekannt,
                    fehler=gescheitert,
                )
            )
    except IntegrityError:
        return None  # gleichzeitig schon verbucht, etwa vom Abgleich: nichts doppelt
    return Verbuchter(schluessel, len(ereignisse), unbekannt, gescheitert)


def berichte_nachholen(zugriff: Zugriff) -> list[str]:
    """Verbucht jeden Bericht im Speicher, der noch nicht verbucht ist. Für den Abgleich."""
    im_speicher = zugriff.speicher.schluessel(f"{BERICHTE}/")
    with zugriff.sitzungen() as sitzung:
        verbucht = set(sitzung.scalars(select(Bericht.schluessel)))
    return [
        schluessel
        for schluessel in sorted(im_speicher - verbucht)  # nach Prüfstand, dann nach Zeit
        if verbuche_bericht(zugriff, schluessel) is not None
    ]
