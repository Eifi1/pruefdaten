"""Meldungen der Datenbank über Änderungen an der Buchführung.

Die Migration 0008 lässt die Datenbank jede Änderung an den Tabellen, die die Oberfläche
zeigt, auf dem Kanal KANAL melden. Die Meldung trägt nur den Namen der Tabelle.

Was nicht in der Datenbank steht, sondern im Speicher, etwa ein Lebenszeichen, meldet
melde() auf demselben Kanal, mit einem Namen statt der Tabelle.
"""

from collections.abc import AsyncGenerator

import psycopg
from sqlalchemy import func, make_url, select
from sqlalchemy.orm import Session, sessionmaker

KANAL = "pruefdaten_aenderung"
# Das erste, was hoere() gibt: Ab jetzt geht keine Meldung mehr verloren
VERBUNDEN = "*"
# So lange wartet hoere() höchstens auf eine Meldung. Dann prüft es, ob die Verbindung noch
# steht: Eine Verbindung, die unterwegs still abreisst, meldet sich sonst nie.
PRUEFEN_NACH_S = 30.0


def melde(sitzungen: sessionmaker[Session], was: str) -> None:
    """Meldet eine Änderung ausserhalb der Buchführung, etwa «lebenszeichen»."""
    with sitzungen.begin() as sitzung:
        sitzung.execute(select(func.pg_notify(KANAL, was)))


def _fuer_psycopg(adresse: str) -> str:
    """Aus der Adresse für SQLAlchemy («postgresql+psycopg://…») die für psycopg."""
    return make_url(adresse).set(drivername="postgresql").render_as_string(hide_password=False)


async def hoere(adresse: str) -> AsyncGenerator[str]:
    """Gibt zuerst VERBUNDEN, dann für jede Änderung den Namen der Tabelle.

    Endet nur mit einem Fehler, wenn die Verbindung abbricht.
    """
    async with await psycopg.AsyncConnection.connect(
        _fuer_psycopg(adresse), autocommit=True
    ) as verbindung:
        await verbindung.execute(f"LISTEN {KANAL}")
        yield VERBUNDEN
        while True:
            async for meldung in verbindung.notifies(timeout=PRUEFEN_NACH_S):
                yield meldung.payload
            await verbindung.execute("SELECT 1")
