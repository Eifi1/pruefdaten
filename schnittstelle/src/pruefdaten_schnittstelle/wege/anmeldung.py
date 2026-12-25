"""Wer angemeldet ist und wie man sich anmeldet.

Diese Wege brauchen keine Rolle: Wer sich anmelden will oder keine hat, soll sehen, woran
es liegt.
"""

from fastapi import APIRouter, Request

from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import handlungen as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import Angemeldet, Lesend, Umgebung

wege = APIRouter(tags=["Anmeldung"])


@wege.get("/anmeldung")
def wie_anmelden(umgebung: Umgebung, anfrage: Request) -> m.Anmeldung:
    """Wie sich die Oberfläche anmeldet. Der einzige Weg ohne Anmeldung."""
    # Die Zugänge der erfundenen Personen bekommt nur, wer auf diesem Rechner sitzt
    von_hier = lokal.von_diesem_rechner(anfrage.client.host if anfrage.client else None)
    return m.Anmeldung(
        art=umgebung.verfahren.art,
        aussteller=umgebung.verfahren.aussteller,
        client=umgebung.verfahren.client,
        umfang=umgebung.verfahren.umfang,
        personen=[
            m.LokalePerson(name=p.name, rollen=sorted(p.rollen), zugang=zugang)
            for zugang, p in (umgebung.verfahren.personen or {}).items()
            if von_hier
        ],
    )


@wege.get("/ich")
def ich(umgebung: Umgebung, person: Angemeldet) -> m.Ich:
    """Wer angemeldet ist, und warum die Person darf, was sie darf."""
    zuordnung = umgebung.verfahren.zuordnung or {}
    return m.Ich(
        name=person.name,
        kennung=person.kennung,
        rollen=sorted(person.rollen),
        gruppen=[m.Gruppe(name=g, rolle=zuordnung.get(g)) for g in person.gruppen],
        gilt_bis=person.gilt_bis,
        aussteller=umgebung.verfahren.aussteller,
    )


@wege.get("/ich/handlungen")
def eigene_handlungen(person: Angemeldet, s: Lesend) -> list[m.Handlung]:
    """Was unter der eigenen Kennung festgehalten ist, das Jüngste zuerst."""
    return abfragen.handlungen(s, person.kennung)
