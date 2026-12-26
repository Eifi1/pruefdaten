"""Der Stand der Plattform, seine Änderungen und die Entscheide dazu."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from pruefdaten_datenbank.aenderungen import VERBUNDEN
from pruefdaten_plattform.betrieb.messrechner import entscheide, liegen_geblieben
from pruefdaten_plattform.verbuchen import abgleich
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import stand as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import (
    Angemeldet,
    Lesend,
    Pruefend,
    Umgebung,
    Verwaltend,
)

# So lange wartet die Oberfläche, bevor sie nach einem Abbruch neu verbindet
WIEDER_VERBINDEN_MS = 3000

wege = APIRouter()


@wege.get("/stand", tags=["Stand"])
def stand(umgebung: Umgebung, s: Lesend) -> m.Stand:
    return abfragen.stand(s, umgebung.speicher)


@wege.get("/stand/offen", tags=["Stand"])
def offen(s: Lesend) -> m.Offen:
    """Nur die Zahl in der Navigation. Jede Seite fragt danach, darum ein eigener Weg."""
    return abfragen.offen(s)


@wege.get("/aenderungen", tags=["Stand"], response_class=EventSourceResponse)
async def aenderungen_live(
    umgebung: Umgebung, person: Angemeldet
) -> AsyncIterator[ServerSentEvent]:
    """Meldet jede Änderung der Buchführung als Server-Sent Event, solange der Strom offen ist.

    Zuerst kommt «bereit», sobald die Schnittstelle auf die Datenbank hört, danach je
    Änderung «aenderung» mit der Tabelle. Nach «bereit» liest die Oberfläche alles neu:
    Was davor geschah, hat sie nicht gehört. Bricht die Verbindung zur Datenbank ab, kommt
    nach dem Neuverbinden wieder «bereit».

    Der Strom endet mit dem Zugang der Person: Ein entzogenes Recht wirkt auch hier. Die
    Oberfläche verbindet dann mit dem erneuerten Zugang neu.
    """
    async with umgebung.verteiler.abonniere() as schlange:
        while True:
            rest = (
                (person.gilt_bis - datetime.now(UTC)).total_seconds() if person.gilt_bis else None
            )
            try:
                was = await asyncio.wait_for(schlange.get(), rest)
            except TimeoutError:
                return
            if was == VERBUNDEN:
                # Ohne data verwirft ein Empfänger das Ereignis (so will es die Norm)
                yield ServerSentEvent(event="bereit", data={}, retry=WIEDER_VERBINDEN_MS)
            else:
                yield ServerSentEvent(event="aenderung", data=m.Aenderung(tabelle=was))


@wege.get("/abgleiche", tags=["Stand"])
def abgleiche(s: Lesend, anzahl: Annotated[int, Query(ge=1, le=200)] = 20) -> list[m.AbgleichAus]:
    return abfragen.abgleiche(s, anzahl)


@wege.post("/abgleiche", tags=["Stand"])
def abgleich_jetzt(umgebung: Umgebung, person: Verwaltend, s: Lesend) -> m.AbgleichAus:
    """Gleicht jetzt ab, ohne auf den Zeitplan zu warten. Rolle: verwaltung."""
    abgleich(umgebung.zugriff, wer=person.wer)
    return abfragen.abgleiche(s, 1)[0]


@wege.get("/ueberwachung", tags=["Stand"])
def ueberwachung(umgebung: Umgebung, s: Lesend) -> m.Ueberwachung:
    """Die Grössen des Stands als einzelne Zahlen, für die Überwachung der IT."""
    return abfragen.ueberwachung(s, umgebung.speicher)


@wege.post("/liegen-geblieben/entscheid", tags=["Stand"])
def entscheid(
    umgebung: Umgebung, person: Pruefend, angaben: m.Entscheid
) -> list[m.LiegenGeblieben]:
    """Entscheidet über eine liegen gebliebene Messung. Rolle: pruefen.

    Der Entscheid liegt im Speicher. Der Übergabedienst führt ihn bei seinem nächsten
    Durchlauf aus: als abgebrochen übergeben oder lokal löschen. Er gilt nur, solange die
    Datei die ist, die auf dem Bildschirm stand.
    """
    ziel = (angaben.pruefstand, angaben.datei)
    offene = liegen_geblieben(umgebung.speicher)
    meldung = next((g for g in offene if (g.pruefstand, g.datei) == ziel), None)
    if meldung is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Diese Meldung gibt es nicht (mehr)")
    if meldung.letzte_aenderung != angaben.letzte_aenderung:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Die Datei hat sich seither geändert. Bitte die neue Meldung ansehen",
        )
    entscheide(umgebung.speicher, meldung, angaben.entscheid, person.wer, datetime.now(UTC))
    return liegen_geblieben(umgebung.speicher)


@wege.get("/profillaeufe", tags=["Stand"])
def profillaeufe(umgebung: Umgebung, s: Lesend, versuch_id: int | None = None) -> m.Profillaeufe:
    """Wie jeder Dauerlauf steht, mit den Grenzen der Regelgüte. Mit versuch_id nur der eine."""
    return abfragen.profillaeufe(s, umgebung.speicher, versuch_id)


@wege.get("/pruefstaende", tags=["Stand"])
def pruefstaende(s: Lesend) -> list[m.PruefstandAus]:
    return abfragen.pruefstaende(s)
