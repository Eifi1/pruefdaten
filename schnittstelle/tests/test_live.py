"""Änderungen der Buchführung live an die Oberfläche, ohne Datenbank."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from pruefdaten_datenbank.aenderungen import VERBUNDEN
from pruefdaten_schnittstelle import live, lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.live import Verteiler
from pruefdaten_schnittstelle.zugang import Person

LEA = Person("Lea Lesen", frozenset({"lesen"}), "k-lea")
PERSONEN = {"kennwort-nur-lesen-000": LEA}


class Datenbank:
    """Spielt die Datenbank: Jede Verbindung meldet VERBUNDEN und dann, was gesendet wird."""

    def __init__(self) -> None:
        self.meldungen: asyncio.Queue[str | Exception] = asyncio.Queue()
        self.verbindungen = 0
        self.offen = 0

    async def hoere(self) -> AsyncIterator[str]:
        self.verbindungen += 1
        self.offen += 1
        try:
            yield VERBUNDEN
            while True:
                meldung = await self.meldungen.get()
                if isinstance(meldung, Exception):
                    raise meldung
                yield meldung
        finally:
            self.offen -= 1


async def _naechste(schlange: asyncio.Queue[str]) -> str:
    return await asyncio.wait_for(schlange.get(), timeout=2)


def test_alle_offenen_stroeme_hoeren_dieselbe_verbindung() -> None:
    async def ablauf() -> None:
        db = Datenbank()
        verteiler = Verteiler(db.hoere)
        async with verteiler.abonniere() as erster, verteiler.abonniere() as zweiter:
            assert await _naechste(erster) == VERBUNDEN
            assert await _naechste(zweiter) == VERBUNDEN
            await db.meldungen.put("datei")
            assert await _naechste(erster) == "datei"
            assert await _naechste(zweiter) == "datei"
            assert db.verbindungen == 1

    asyncio.run(ablauf())


def test_wer_spaeter_kommt_hoert_gleich_verbunden() -> None:
    async def ablauf() -> None:
        db = Datenbank()
        verteiler = Verteiler(db.hoere)
        async with verteiler.abonniere() as erster:
            assert await _naechste(erster) == VERBUNDEN
            async with verteiler.abonniere() as spaeter:
                assert await _naechste(spaeter) == VERBUNDEN

    asyncio.run(ablauf())


def test_nach_einem_abbruch_wird_neu_verbunden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live, "WARTEN_NACH_FEHLER_S", 0)

    async def ablauf() -> None:
        db = Datenbank()
        verteiler = Verteiler(db.hoere)
        async with verteiler.abonniere() as schlange:
            assert await _naechste(schlange) == VERBUNDEN
            await db.meldungen.put(OSError("Verbindung weg"))
            # Wieder VERBUNDEN heisst für die Oberfläche: alles neu lesen
            assert await _naechste(schlange) == VERBUNDEN
            assert db.verbindungen == 2

    asyncio.run(ablauf())


def test_ohne_zuhoerer_steht_keine_verbindung() -> None:
    async def ablauf() -> None:
        db = Datenbank()
        verteiler = Verteiler(db.hoere)
        async with verteiler.abonniere() as schlange:
            assert await _naechste(schlange) == VERBUNDEN
            assert db.offen == 1
        await asyncio.sleep(0)
        assert db.offen == 0

    asyncio.run(ablauf())


def test_strom_braucht_eine_anmeldung() -> None:
    schnittstelle = TestClient(
        anwendung(
            None,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            "pruefdaten",
            lokal.verfahren(PERSONEN),
            aenderungen=Datenbank().hoere,
        )
    )

    assert schnittstelle.get("/api/aenderungen").status_code == 401


def test_strom_meldet_bereit_und_dann_die_aenderungen() -> None:
    async def zwei_meldungen() -> AsyncIterator[str]:
        yield VERBUNDEN
        yield "datei"
        await asyncio.Event().wait()  # die Datenbank schweigt danach

    schnittstelle = TestClient(
        anwendung(None, None, "pruefdaten", lokal.verfahren(PERSONEN), aenderungen=zwei_meldungen)  # type: ignore[arg-type]
    )
    with schnittstelle.stream(
        "GET", "/api/aenderungen", headers={"Authorization": "Bearer kennwort-nur-lesen-000"}
    ) as antwort:
        assert antwort.headers["content-type"].startswith("text/event-stream")
        zeilen: list[str] = []
        for zeile in antwort.iter_lines():
            zeilen.append(zeile)
            if zeile.startswith('data: {"tabelle"'):
                break

    assert zeilen == [
        "event: bereit",
        "data: {}",
        "retry: 3000",
        "",
        "event: aenderung",
        'data: {"tabelle":"datei"}',
    ]


def test_strom_endet_mit_dem_zugang() -> None:
    """Danach verbindet die Oberfläche neu, und dabei wird der Zugang wieder geprüft."""

    async def schweigt() -> AsyncIterator[str]:
        yield VERBUNDEN
        await asyncio.Event().wait()

    bald = datetime.now(UTC) + timedelta(seconds=1)
    personen = {"kennwort-nur-lesen-000": replace(LEA, gilt_bis=bald)}
    schnittstelle = TestClient(
        anwendung(None, None, "pruefdaten", lokal.verfahren(personen), aenderungen=schweigt)  # type: ignore[arg-type]
    )

    antwort = schnittstelle.get(
        "/api/aenderungen", headers={"Authorization": "Bearer kennwort-nur-lesen-000"}
    )

    assert "bereit" in antwort.text
    assert datetime.now(UTC) >= bald
