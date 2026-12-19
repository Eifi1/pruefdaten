"""Die Datenbank meldet Änderungen an der Buchführung, sobald sie abgeschlossen sind."""

import asyncio
from collections.abc import AsyncIterator

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pruefdaten_datenbank.aenderungen import VERBUNDEN, hoere
from pruefdaten_datenbank.modelle import Abgleichslauf, Datei, Pruefstand


def _neue_datei(motor: Engine, *, abschliessen: bool) -> None:
    with Session(motor) as sitzung:
        stand = Pruefstand(name="P1")
        sitzung.add(stand)
        sitzung.flush()
        sitzung.add(
            Datei(schluessel="rohdaten/P1/2026/03/04/P1-V001_0001.tdms", pruefstand_id=stand.id)
        )
        sitzung.flush()
        if abschliessen:
            sitzung.commit()
        else:
            sitzung.rollback()


def _abgleich(motor: Engine) -> None:
    with Session(motor) as sitzung:
        sitzung.add(
            Abgleichslauf(
                wer="test",
                vorsatz="rohdaten/",
                nachverbucht=0,
                nachquittiert=0,
                fehlt_im_speicher=0,
                wieder_da=0,
                schluessel={},
            )
        )
        sitzung.commit()


def _adresse(motor: Engine) -> str:
    return motor.url.render_as_string(hide_password=False)


async def _naechste(strom: AsyncIterator[str]) -> str:
    return await asyncio.wait_for(anext(strom), timeout=5)


def test_neue_datei_wird_gemeldet(datenbank: Engine) -> None:
    async def ablauf() -> list[str]:
        strom = hoere(_adresse(datenbank))
        try:
            gesehen = [await _naechste(strom)]
            await asyncio.to_thread(_neue_datei, datenbank, abschliessen=True)
            gesehen.append(await _naechste(strom))
            return gesehen
        finally:
            await strom.aclose()

    # Pruefstand meldet nichts: Die Oberfläche zeigt ihn nur mit seinen Dateien
    assert asyncio.run(ablauf()) == [VERBUNDEN, "datei"]


def test_zurueckgerollt_wird_nichts_gemeldet(datenbank: Engine) -> None:
    async def ablauf() -> str:
        strom = hoere(_adresse(datenbank))
        try:
            assert await _naechste(strom) == VERBUNDEN
            await asyncio.to_thread(_neue_datei, datenbank, abschliessen=False)
            await asyncio.to_thread(_abgleich, datenbank)
            return await _naechste(strom)
        finally:
            await strom.aclose()

    assert asyncio.run(ablauf()) == "abgleich"
