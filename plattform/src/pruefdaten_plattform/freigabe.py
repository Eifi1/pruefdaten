"""Freigabe einer Version der Rechenvorschrift.

Die Plattform rechnet immer mit der Version der Fachlogik, die installiert ist, und trägt
sie beim ersten Kennwert ein. Sichtbar werden ihre Kennwerte für das Labor erst mit der
Freigabe. Danach rechnet die Neuberechnung die älteren Dateien nach. Bis eine Datei
nachgerechnet ist, zeigt die Sicht für sie die Werte der vorigen freigegebenen Version.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select

from pruefdaten_datenbank.modelle import Rechenvorschrift
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von, rolle_von
from pruefdaten_plattform.kennwerte import trage_version_ein


@dataclass(frozen=True)
class Version:
    version: str
    freigegeben_am: datetime | None
    freigegeben_von: str | None


def gib_frei(
    sitzungen: Sitzungen,
    version: str,
    wer: Wer,
    *,
    bemerkung: str | None = None,
    jetzt: datetime | None = None,
) -> bool:
    """Gibt die Version frei. False, wenn sie schon freigegeben war: Dann ändert sich nichts."""
    with sitzungen.begin() as sitzung:
        trage_version_ein(sitzung, version)
        eintrag = sitzung.scalars(
            select(Rechenvorschrift).where(Rechenvorschrift.version == version).with_for_update()
        ).one()
        if eintrag.freigegeben_am is not None:
            return False
        eintrag.freigegeben_am = jetzt or datetime.now(UTC)
        eintrag.freigegeben_von = name_von(wer)
        eintrag.freigegeben_kennung = kennung_von(wer)
        eintrag.freigegeben_rolle = rolle_von(wer)
        eintrag.bemerkung = bemerkung
        return True


def ist_freigegeben(sitzungen: Sitzungen, version: str) -> bool:
    with sitzungen() as sitzung:
        eintrag = sitzung.get(Rechenvorschrift, version)
        return eintrag is not None and eintrag.freigegeben_am is not None


def versionen(sitzungen: Sitzungen) -> list[Version]:
    with sitzungen() as sitzung:
        return [
            Version(r.version, r.freigegeben_am, r.freigegeben_von)
            for r in sitzung.scalars(select(Rechenvorschrift).order_by(Rechenvorschrift.version))
        ]
