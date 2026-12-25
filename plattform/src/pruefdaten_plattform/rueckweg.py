"""Rückweg: Was der Übergabedienst über Abholen und Löschen berichtet, kommt in die Buchführung.

Ein Bericht liegt unter berichte/<Prüfstand>/<Jahr>/<Monat>/<Tag>/<Zeit>.json und nennt der
Reihe nach, was ein Durchlauf auf dem Messrechner getan hat:

  abgeholt    die Quittung einer Fassung, erkannt an Schlüssel und SHA-256
  geloescht   die Datei auf dem Messrechner, mit dem Grund: frist oder platzmangel
  wieder_da   eine gelöschte Datei liegt mit gleichem Inhalt wieder im Ordner

Der Eingang verbucht einen Bericht, sobald der Speicher ihn meldet. Der Abgleich holt nach,
was dabei verloren ging. Jeder Bericht wird einmal verbucht: Kommt er doppelt, zählt der
erste. Kommen zwei in falscher Reihenfolge, entscheidet die Zeit der Ereignisse.
"""

import json
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import Bericht, Datei, Fassung
from pruefdaten_plattform import BERICHTE
from pruefdaten_plattform.speicher import Speicher

type Sitzungen = sessionmaker[Session]

ABGEHOLT, GELOESCHT, WIEDER_DA = "abgeholt", "geloescht", "wieder_da"


@dataclass(frozen=True)
class Verbuchter:
    schluessel: str
    ereignisse: int
    unbekannt: int  # zu einer Fassung, die die Buchführung nicht kennt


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


def verbuche_bericht(
    sitzungen: Sitzungen, speicher: Speicher, schluessel: str
) -> Verbuchter | None:
    """Verbucht einen Bericht. None, wenn es ihn nicht gibt oder er schon verbucht ist."""
    with sitzungen() as sitzung:
        if sitzung.scalar(select(Bericht.id).where(Bericht.schluessel == schluessel)):
            return None
    roh = speicher.lies(schluessel)
    if roh is None:
        return None
    inhalt = json.loads(roh)
    ereignisse = inhalt.get("ereignisse") or []
    unbekannt = 0
    try:
        with sitzungen.begin() as sitzung:
            for e in ereignisse:
                fassungen = sitzung.scalars(
                    select(Fassung)
                    .join(Datei, Datei.id == Fassung.datei_id)
                    .where(Datei.schluessel == e["schluessel"], Fassung.sha256 == e["sha256"])
                    .with_for_update()
                ).all()
                if not fassungen:
                    unbekannt += 1
                for fassung in fassungen:
                    _wende_an(fassung, e["art"], datetime.fromisoformat(e["am"]), e.get("grund"))
            sitzung.add(
                Bericht(
                    schluessel=schluessel,
                    pruefstand=str(inhalt.get("pruefstand")),
                    zeit=datetime.fromisoformat(inhalt["zeit"]),
                    ereignisse=len(ereignisse),
                    unbekannt=unbekannt,
                )
            )
    except IntegrityError:
        return None  # gleichzeitig schon verbucht, etwa vom Abgleich: nichts doppelt
    return Verbuchter(schluessel, len(ereignisse), unbekannt)


def berichte_nachholen(sitzungen: Sitzungen, speicher: Speicher) -> list[str]:
    """Verbucht jeden Bericht im Speicher, der noch nicht verbucht ist. Für den Abgleich."""
    im_speicher = speicher.schluessel(f"{BERICHTE}/")
    with sitzungen() as sitzung:
        verbucht = set(sitzung.scalars(select(Bericht.schluessel)))
    return [
        schluessel
        for schluessel in sorted(im_speicher - verbucht)  # nach Prüfstand, dann nach Zeit
        if verbuche_bericht(sitzungen, speicher, schluessel) is not None
    ]
