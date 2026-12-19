"""Verteilt die Änderungsmeldungen der Datenbank an alle offenen Ströme der Oberfläche.

Eine einzige Verbindung hört auf die Datenbank, gleich wie viele Fenster offen sind. Sie
steht nur, solange jemand zuhört. Bricht sie ab, baut der Verteiler sie neu auf und gibt
allen danach wieder VERBUNDEN: Was in der Lücke geschah, hat niemand gehört, und die
Oberfläche liest dann alles neu.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Callable

from pruefdaten_datenbank.aenderungen import VERBUNDEN

type Quelle = Callable[[], AsyncIterator[str]]

# So viele Meldungen darf ein Strom zurückliegen. Was darüber hinaus kommt, fällt weg: Die
# Oberfläche liest ohnehin bei jeder Meldung alles neu, eine mehr oder weniger ändert nichts.
RUECKSTAU = 100
WARTEN_NACH_FEHLER_S = 2.0

log = logging.getLogger(__name__)


class Verteiler:
    def __init__(self, quelle: Quelle) -> None:
        self._quelle = quelle
        self._abos: set[asyncio.Queue[str]] = set()
        self._lauf: asyncio.Task[None] | None = None
        self._verbunden = False

    @contextlib.asynccontextmanager
    async def abonniere(self) -> AsyncIterator[asyncio.Queue[str]]:
        """Eine Schlange mit VERBUNDEN und den Namen geänderter Tabellen, solange offen."""
        schlange: asyncio.Queue[str] = asyncio.Queue(maxsize=RUECKSTAU)
        if self._verbunden:
            schlange.put_nowait(VERBUNDEN)
        self._abos.add(schlange)
        if self._lauf is None or self._lauf.done():
            self._lauf = asyncio.create_task(self._hoere())
        try:
            yield schlange
        finally:
            self._abos.discard(schlange)
            if not self._abos and self._lauf is not None:
                self._lauf.cancel()
                self._lauf = None
                self._verbunden = False

    def _verteile(self, was: str) -> None:
        for schlange in self._abos:
            with contextlib.suppress(asyncio.QueueFull):
                schlange.put_nowait(was)

    async def _hoere(self) -> None:
        while True:
            try:
                async for was in self._quelle():
                    self._verbunden = self._verbunden or was == VERBUNDEN
                    self._verteile(was)
            except asyncio.CancelledError:
                raise
            except Exception as fehler:  # jeder Abbruch heisst: neu verbinden
                log.warning("Änderungen der Datenbank nicht mehr zu hören: %s", fehler)
            self._verbunden = False
            await asyncio.sleep(WARTEN_NACH_FEHLER_S)
