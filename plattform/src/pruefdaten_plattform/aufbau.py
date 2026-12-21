"""Den Aufbau älterer Fassungen nachtragen: Dateikopf, Gruppen, Kanäle.

Seit Migration 0016 hält jede Untersuchung den Aufbau ihrer Fassung fest. Mit ihm lässt
sich eine neue Regel an alten Dateien prüfen, ohne sie zu laden. Fassungen, die davor
untersucht wurden, liest der Abgleich nach und nach: die jüngsten zuerst, wenige je Lauf.
"""

import tempfile
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import Datei, Fassung
from pruefdaten_plattform.lesen import NichtLesbar, als_json, lies_struktur
from pruefdaten_plattform.speicher import Speicher

type Sitzungen = sessionmaker[Session]

JE_LAUF = 20


def trage_aufbau_nach(
    sitzungen: Sitzungen, speicher: Speicher, hoechstens: int = JE_LAUF
) -> list[str]:
    """Liest den Aufbau von Fassungen ohne ihn. Gibt die Schlüssel der Dateien zurück.

    Eine unlesbare Datei wird vermerkt, damit sie nicht in jedem Lauf wiederkommt.
    """
    with sitzungen() as sitzung:
        offen = sitzung.execute(
            select(Fassung.id, Datei.schluessel, Fassung.speicher_fassung)
            .join(Datei, Datei.id == Fassung.datei_id)
            .where(~Datei.deleted, Fassung.aufbau.is_(None))
            .order_by(Fassung.eingegangen_am.desc(), Fassung.id.desc())
            .limit(hoechstens)
        ).all()
    erledigt = []
    for fassung_id, schluessel, kennung in offen:
        with tempfile.TemporaryDirectory(prefix="pruefdaten-") as ordner:
            pfad = Path(ordner) / "messdatei.tdms"
            aufbau: dict[str, Any]
            try:
                speicher.hole(schluessel, kennung, pfad)
                s = lies_struktur(pfad)
                aufbau = {"eigenschaften": s.eigenschaften, "kanaele": s.kanaele}
            except NichtLesbar as fehler:
                aufbau = {"eigenschaften": {}, "kanaele": [], "nicht_lesbar": str(fehler)}
            except ClientError as fehler:
                if fehler.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
                    raise  # der Speicher hat ein anderes Problem: beim nächsten Lauf wieder
                grund = "Die Fassung ist im Speicher nicht zu finden"
                aufbau = {"eigenschaften": {}, "kanaele": [], "nicht_lesbar": grund}
        with sitzungen.begin() as sitzung:
            sitzung.execute(
                update(Fassung)
                .where(Fassung.id == fassung_id, Fassung.aufbau.is_(None))
                .values(aufbau=als_json(aufbau))
            )
        erledigt.append(schluessel)
    return erledigt
