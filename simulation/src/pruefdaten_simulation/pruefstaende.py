"""Simulierte Prüfstände für die Entwicklung, mit ihren Übergabediensten.

Die Oberfläche stösst hier einen Lastzyklus an. Der simulierte Prüfstand schreibt ihn wie
ein Messprogramm: langsam, zuerst unter vorläufigem Namen, in den Ordner seines
Messrechners. Der Übergabedienst des Prüfstands läuft im selben Prozess und bringt die
Datei auf den echten Weg: Speicher, Eingang, Steuerung.

Nur für die Entwicklung: ohne Anmeldung und nur auf 127.0.0.1. Im Betrieb läuft dieser
Dienst nicht, und die Oberfläche zeigt die Seite dann nicht.

  GET  /simulation/            die Prüfstände, ihr Dauerlauf und was sie gerade schreiben
  POST /simulation/lastzyklus  einen oder mehrere Lastzyklen schreiben lassen, auch einen
                               ganzen Dauerlauf bis zur geplanten Länge
  POST /simulation/anhalten    einen laufenden Dauerlauf nach dem laufenden Lastzyklus anhalten
"""

import contextlib
import dataclasses
import logging
import os
import random
import re
import sqlite3
import threading
import time
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import numpy as np
import uvicorn
from fastapi import APIRouter, FastAPI, HTTPException, status
from nptdms import TdmsFile
from pydantic import BaseModel, Field

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.speicher import S3Speicher
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.modell import Dauerlauf
from pruefdaten_simulation.schreiber import (
    FORMEN,
    SEGMENTE,
    VORLAEUFIG,
    dateiname,
    schreibe_fremd,
    schreibe_lastzyklus,
)

WURZEL = Path(__file__).resolve().parents[3]
ORDNER = WURZEL / "daten" / "messrechner"
JOURNALE = WURZEL / "daten" / "journal"
PORT = 9030
PAUSE_S = 5.0  # zwischen zwei Durchläufen eines Übergabedienstes
GEPLANT = 20  # Lastzyklen eines neuen Dauerlaufs, wenn nichts anderes verlangt ist
HOECHSTENS = 1000  # Lastzyklen in einem Auftrag

log = logging.getLogger("pruefstaende")

type Stoerfall = Literal[
    "normal", "regelabweichung", "kanal-fehlt", "abbruch", "nachlieferung", "doppelt", "fremd"
]

STOERFAELLE: dict[str, str] = {
    "normal": "ein gewöhnlicher Lastzyklus",
    "regelabweichung": "der Regler folgt dem Soll schlecht, die Regelgüte reisst die Grenzen",
    "kanal-fehlt": "ohne Temperatur, als wäre der Aufnehmer abgesteckt",
    "abbruch": "der Lauf bricht nach der Hälfte ab, die vorläufige Datei bleibt liegen",
    "nachlieferung": "der letzte Lastzyklus kommt mit anderem Inhalt noch einmal",
    "doppelt": "der letzte Lastzyklus kommt mit gleichem Inhalt noch einmal",
    "fremd": "eine Datei eines Messprogramms, das keine Regel kennt",
}
MIT_DAUERLAUF = [s for s in STOERFAELLE if s != "fremd"]

_NAME = re.compile(r"^(?P<versuch>.+-V(?P<nummer>\d{3}))_(?P<nr>\d{4})\.tdms$")


class Auftrag(BaseModel):
    pruefstand: str
    stoerfall: Stoerfall = "normal"
    stoerfall_ab: int | None = Field(None, ge=1)  # erst ab diesem Lastzyklus, sonst alle
    anzahl: int = Field(1, ge=1, le=HOECHSTENS)
    bis_zum_ende: bool = False  # statt anzahl: alle Lastzyklen bis zur geplanten Länge
    sekunden: float = Field(20.0, ge=0, le=600)  # so lange schreibt er an einem Lastzyklus
    pause_s: float = Field(10.0, ge=0, le=3600)  # zwischen zwei Lastzyklen
    neuer_dauerlauf: bool = False
    lastzyklen_geplant: int = Field(GEPLANT, ge=1, le=HOECHSTENS)  # für einen neuen Dauerlauf


class Anhalten(BaseModel):
    pruefstand: str


class Angestossen(BaseModel):
    pruefstand: str
    versuch: str | None
    lastzyklen: list[int]


class PruefstandAus(BaseModel):
    name: str
    programm: str | None
    versuch: str | None
    letzter_lastzyklus: int | None
    lastzyklen_geplant: int | None
    schreibt: str | None  # die Datei, die er gerade schreibt
    laeuft_bis: int | None  # ein Dauerlauf läuft bis zu diesem Lastzyklus
    haelt_an: bool  # hält nach dem laufenden Lastzyklus an
    stoerfaelle: list[str]


class Uebersicht(BaseModel):
    pruefstaende: list[PruefstandAus]
    stoerfaelle: dict[str, str]


@dataclasses.dataclass
class Pruefstand:
    name: str
    vorlage: Dauerlauf | None  # ohne: nur fremde Dateien
    schreibt: str | None = None
    laeuft_bis: int | None = None
    sperre: threading.Lock = dataclasses.field(default_factory=threading.Lock)
    halt: threading.Event = dataclasses.field(default_factory=threading.Event)

    @property
    def ordner(self) -> Path:
        return ORDNER / self.name

    def _bekannte_namen(self) -> set[str]:
        """Was im Ordner liegt und was der Übergabedienst je übergeben hat."""
        namen = {p.name.removesuffix(VORLAEUFIG) for p in self.ordner.glob("*.tdms*")}
        journal = JOURNALE / f"{self.name}.sqlite"
        if journal.exists():
            verbindung = sqlite3.connect(f"file:{journal}?mode=ro", uri=True)
            # Ein frisches Journal hat die Tabelle noch nicht
            with contextlib.closing(verbindung), contextlib.suppress(sqlite3.OperationalError):
                gelesen = verbindung.execute("SELECT datei FROM uebergabe")
                namen |= {Path(z[0]).name for z in gelesen}
        return namen

    def stand(self) -> tuple[str | None, int]:
        """Der jüngste Versuch und sein letzter Lastzyklus."""
        if self.vorlage is None:
            return None, 0
        bisher = [m for n in self._bekannte_namen() if (m := _NAME.match(n))]
        if not bisher:
            return self.vorlage.versuch, 0
        juengster = max(bisher, key=lambda m: (int(m["nummer"]), int(m["nr"])))
        versuch = juengster["versuch"]
        return versuch, max(int(m["nr"]) for m in bisher if m["versuch"] == versuch)

    def geplant(self, versuch: str | None) -> int:
        """Die geplante Länge des Dauerlaufs, aus dem Dateikopf seines jüngsten Lastzyklus."""
        if self.vorlage is None or versuch is None:
            return GEPLANT
        eigenschaft = FORMEN[self.vorlage.programm].stammdaten["lastzyklen_geplant"]
        dateien = sorted(self.ordner.glob(f"{versuch}_*.tdms"))
        if dateien:
            with contextlib.suppress(Exception):
                return int(TdmsFile.read_metadata(dateien[-1]).properties[eigenschaft])
        return GEPLANT

    def dauerlauf(self, versuch: str, nr: int, geplant: int) -> Dauerlauf:
        """Der Dauerlauf, in dem der Lastzyklus nr jetzt beginnt."""
        assert self.vorlage is not None
        jetzt = datetime.now(UTC).replace(microsecond=0)
        takt = timedelta(seconds=self.vorlage.dauer_s + self.vorlage.pause_s)
        return dataclasses.replace(
            self.vorlage, versuch=versuch, lastzyklen=geplant, start=jetzt - (nr - 1) * takt
        )


def _pruefstaende() -> dict[str, Pruefstand]:
    vorlagen = {d.pruefstand: d for d in dauerlaeufe(gesamt=GEPLANT)}
    return {name: Pruefstand(name, vorlagen.get(name)) for name in ("P1", "P2", "P3", "P4", "P5")}


def _schreibe(
    p: Pruefstand, a: Auftrag, versuch: str | None, nummern: list[int], geplant: int
) -> None:
    """Läuft im eigenen Faden: schreibt die Lastzyklen nacheinander, bis angehalten wird."""
    pause_s = a.sekunden / max(SEGMENTE - 1, 1)
    saat = random.randrange(1 << 30)

    def pause() -> None:
        time.sleep(pause_s)

    try:
        for i, nr in enumerate(nummern):
            # Anhalten gilt zwischen zwei Lastzyklen: Keiner bleibt halb liegen
            if i > 0 and (p.halt.wait(a.pause_s) or p.halt.is_set()):
                break
            if a.stoerfall == "fremd":
                p.schreibt = f"log_{nr:04d}.tdms"
                schreibe_fremd(p.ordner, np.random.default_rng([saat, nr]), nr)
                continue
            assert versuch is not None
            d = p.dauerlauf(versuch, nr, geplant)
            p.schreibt = dateiname(d, nr)
            fall = a.stoerfall if a.stoerfall_ab is None or nr >= a.stoerfall_ab else "normal"
            if fall == "doppelt":
                _noch_einmal(p.ordner / dateiname(d, nr))
                continue
            variante = random.randrange(1, 1 << 20) if fall == "nachlieferung" else 0
            schreibe_lastzyklus(
                d,
                nr,
                p.ordner,
                zufall(saat, d, nr, variante),
                pause=pause,
                abbruch_nach=SEGMENTE // 2 if fall == "abbruch" else None,
                ohne=frozenset({"temperatur"}) if fall == "kanal-fehlt" else frozenset(),
                regelfehler=0.1 if fall == "regelabweichung" else 0.0,
            )
            if fall == "abbruch":
                break  # der Lauf ist abgebrochen, wie an einem echten Prüfstand
    except Exception:
        log.exception("%s konnte nicht schreiben", p.name)
    finally:
        p.schreibt = None
        p.laeuft_bis = None
        p.halt.clear()
        p.sperre.release()


def _noch_einmal(pfad: Path) -> None:
    """Schreibt die Datei mit gleichem Inhalt neu, wie ein Messprogramm, das sie wiederholt."""
    inhalt = pfad.read_bytes()
    vorlaeufig = pfad.with_name(pfad.name + VORLAEUFIG)
    vorlaeufig.write_bytes(inhalt)
    vorlaeufig.replace(pfad)


def wege(pruefstaende: dict[str, Pruefstand]) -> APIRouter:
    router = APIRouter(prefix="/simulation", tags=["Simulation"])

    @router.get("/")
    def uebersicht() -> Uebersicht:
        zeilen = []
        for p in pruefstaende.values():
            versuch, letzter = p.stand()
            zeilen.append(
                PruefstandAus(
                    name=p.name,
                    programm=p.vorlage.programm if p.vorlage else None,
                    versuch=versuch,
                    letzter_lastzyklus=letzter or None,
                    lastzyklen_geplant=p.geplant(versuch) if p.vorlage else None,
                    schreibt=p.schreibt,
                    laeuft_bis=p.laeuft_bis,
                    haelt_an=p.halt.is_set(),
                    stoerfaelle=MIT_DAUERLAUF if p.vorlage else ["fremd"],
                )
            )
        return Uebersicht(pruefstaende=zeilen, stoerfaelle=STOERFAELLE)

    @router.post("/lastzyklus", status_code=status.HTTP_202_ACCEPTED)
    def lastzyklus(a: Auftrag) -> Angestossen:
        p = pruefstaende.get(a.pruefstand)
        if p is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Prüfstand {a.pruefstand} gibt es nicht"
            )
        if (p.vorlage is None) != (a.stoerfall == "fremd"):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{p.name} kennt den Störfall «{a.stoerfall}» nicht",
            )
        if a.stoerfall_ab is not None and a.stoerfall in ("nachlieferung", "doppelt", "fremd"):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"«{a.stoerfall}» betrifft keinen neuen Lastzyklus und gilt darum nicht ab einem",
            )
        if not p.sperre.acquire(blocking=False):
            raise HTTPException(status.HTTP_409_CONFLICT, f"{p.name} schreibt schon {p.schreibt}")
        try:
            versuch, letzter = p.stand()
            geplant = p.geplant(versuch)
            if a.stoerfall == "fremd":
                fremde = [n for n in p._bekannte_namen() if n.startswith("log_")]
                nummern = list(range(len(fremde) + 1, len(fremde) + 1 + a.anzahl))
            elif a.stoerfall in ("nachlieferung", "doppelt"):
                if not letzter:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, f"{p.name} hat noch nichts gemessen"
                    )
                if (
                    a.stoerfall == "doppelt"
                    and not (p.ordner / f"{versuch}_{letzter:04d}.tdms").exists()
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        f"Der letzte Lastzyklus liegt nicht mehr auf dem Messrechner von {p.name}",
                    )
                nummern = [letzter]
            else:
                if a.neuer_dauerlauf and versuch is not None:
                    nummer = int(versuch.rsplit("-V", 1)[1]) + 1
                    versuch, letzter, geplant = f"{p.name}-V{nummer:03d}", 0, a.lastzyklen_geplant
                anzahl = geplant - letzter if a.bis_zum_ende else a.anzahl
                if anzahl < 1:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        f"{versuch} hat schon alle {geplant} Lastzyklen. Einen neuen Dauerlauf "
                        "beginnen?",
                    )
                nummern = list(range(letzter + 1, letzter + 1 + anzahl))
        except BaseException:
            p.sperre.release()
            raise
        # Schon jetzt, nicht erst im Faden: Wer gleich nachfragt, sieht, was er schreibt
        p.schreibt = (
            f"log_{nummern[0]:04d}.tdms" if versuch is None else f"{versuch}_{nummern[0]:04d}.tdms"
        )
        p.laeuft_bis = nummern[-1] if len(nummern) > 1 else None
        threading.Thread(
            target=_schreibe, args=(p, a, versuch, nummern, geplant), daemon=True
        ).start()
        return Angestossen(pruefstand=p.name, versuch=versuch, lastzyklen=nummern)

    @router.post("/anhalten", status_code=status.HTTP_202_ACCEPTED)
    def anhalten(a: Anhalten) -> PruefstandAus:
        """Hält einen Dauerlauf nach dem laufenden Lastzyklus an."""
        p = pruefstaende.get(a.pruefstand)
        if p is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Prüfstand {a.pruefstand} gibt es nicht"
            )
        if p.schreibt is None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"{p.name} schreibt gerade nichts")
        p.halt.set()
        return next(z for z in uebersicht().pruefstaende if z.name == p.name)

    return router


def uebergabe_dauernd(name: str, halt: threading.Event, pause_s: float = PAUSE_S) -> None:
    """Der Übergabedienst eines Prüfstands, bis halt gesetzt ist. Im eigenen Faden."""
    e = Einstellung(
        pruefstand=name,
        ordner=ORDNER / name,
        journal=JOURNALE / f"{name}.sqlite",
        endpunkt=os.environ.get("SPEICHER_ENDPUNKT", "http://localhost:9000"),
        bucket=os.environ.get("SPEICHER_BUCKET", "pruefdaten"),
        pause_s=pause_s,
    )
    e.ordner.mkdir(parents=True, exist_ok=True)
    speicher = S3Speicher(
        e.endpunkt, e.bucket, os.environ["SPEICHER_ZUGANG"], os.environ["SPEICHER_GEHEIMNIS"]
    )
    journal = Journal(e.journal)  # SQLite gehört dem Faden, der es öffnet
    dienst = Uebergabe(e, speicher, journal)
    try:
        while not halt.is_set():
            try:
                dienst.durchlauf()
            except Exception:
                log.exception("Übergabedienst %s", name)
            halt.wait(pause_s)
    finally:
        journal.schliesse()


def anwendung(
    pruefstaende: dict[str, Pruefstand] | None = None,
    dienst: Callable[[str, threading.Event], None] | None = uebergabe_dauernd,
) -> FastAPI:
    """dienst läuft je Prüfstand im eigenen Faden. Ohne dienst laufen keine Übergabedienste."""
    staende = pruefstaende if pruefstaende is not None else _pruefstaende()

    @contextlib.asynccontextmanager
    async def lebenszeit(_: FastAPI) -> AsyncIterator[None]:
        halt = threading.Event()
        faeden = [
            threading.Thread(target=dienst, args=(name, halt), daemon=True)
            for name in (staende if dienst else [])
        ]
        for faden in faeden:
            faden.start()
        yield
        halt.set()
        for faden in faeden:
            faden.join(timeout=10)

    app = FastAPI(title="pruefdaten: simulierte Prüfstände", lifespan=lebenszeit)
    app.include_router(wege(staende))
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(anwendung(), host="127.0.0.1", port=PORT)
