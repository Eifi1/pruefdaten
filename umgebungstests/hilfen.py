"""Was mehrere Tests der Umgebung brauchen."""

from collections.abc import Callable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_datenbank.modelle import Datei, Ereignis, Fassung

type Hochladen = Callable[[Path, str], str]
type Messrechner = Callable[[str], Uebergabe]
type Sitzungen = sessionmaker[Session]


def fassungen(sitzungen: Sitzungen, schluessel: str) -> list[Fassung]:
    with sitzungen() as sitzung:
        return list(
            sitzung.scalars(
                select(Fassung)
                .join(Datei, Datei.id == Fassung.datei_id)
                .where(Datei.schluessel == schluessel)
                .order_by(Fassung.nummer)
            )
        )


def ereignisse(sitzungen: Sitzungen) -> list[tuple[str | None, str, str | None]]:
    """Alle Ereignisse der Buchführung als (Status alt, Status neu, Grund)."""
    with sitzungen() as sitzung:
        return [
            (e.status_alt, e.status_neu, e.grund)
            for e in sitzung.scalars(select(Ereignis).order_by(Ereignis.id))
        ]


def datei(sitzungen: Sitzungen, schluessel: str) -> Datei:
    with sitzungen() as sitzung:
        return sitzung.scalars(select(Datei).where(Datei.schluessel == schluessel)).one()
