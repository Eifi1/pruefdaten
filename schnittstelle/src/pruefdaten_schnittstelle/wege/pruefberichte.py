"""Prüfberichte und Vergleiche: erstellen, freigeben, weitergeben."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Response, status

from pruefdaten_plattform.pruefbericht.ablage import (
    DatenFehlen,
    NichtAbzulegen,
    NichtFreizugeben,
    Reihe,
    erstelle,
    erstelle_zum_vergleich,
    lege_vergleich_ab,
    pdf_schluessel,
    reihe_von,
)
from pruefdaten_plattform.pruefbericht.ablage import gib_frei as bericht_gib_frei
from pruefdaten_plattform.pruefbericht.daten import NichtsZuBerichten, Unpassend
from pruefdaten_plattform.pruefbericht.laufvergleich import (
    HOECHSTENS,
    MINDESTENS,
    erstelle_vergleich,
)
from pruefdaten_plattform.pruefbericht.setzen import SatzFehler
from pruefdaten_plattform.pruefbericht.weitergabe import NichtFreigegeben, halte_fest
from pruefdaten_plattform.pruefbericht.weitergabe import kunden as bekannte_kunden
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import pruefberichte as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import (
    Angemeldet,
    Fachlich,
    Lesend,
    Pruefend,
    Umgebung,
    Weitergebend,
    oder_404,
)

wege = APIRouter()


def _pdf(name: str, inhalt: bytes) -> Response:
    return Response(
        inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


@contextmanager
def _berichtsfehler() -> Iterator[None]:
    """Was beim Erstellen und Freigeben von Berichten schiefgeht, als Antwort mit Begründung."""
    try:
        yield
    except Unpassend as fehler:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(fehler)) from fehler
    except LookupError as fehler:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
    except (
        NichtsZuBerichten,
        DatenFehlen,
        NichtAbzulegen,
        NichtFreizugeben,
        NichtFreigegeben,
    ) as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    except SatzFehler as fehler:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(fehler)) from fehler


def _berichte(umgebung: Umgebung, reihe: Reihe) -> m.Pruefberichte:
    was = "Den Versuch" if reihe.art == "versuch" else "Den Vergleich"
    with umgebung.sitzungen() as s:
        return oder_404(abfragen.pruefberichte(s, reihe), was)


def _neu_oder_409(neu: bool, nummer: int) -> None:
    if not neu:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Fassung {nummer} zeigt schon den heutigen Stand"
        )


@wege.get("/versuche/{versuch_id}/pruefberichte", tags=["Prüfberichte"])
def pruefberichte(umgebung: Umgebung, versuch_id: int) -> m.Pruefberichte:
    """Alle Fassungen des Prüfberichts zu einem Dauerlauf, die jüngste zuerst."""
    return _berichte(umgebung, Reihe("versuch", versuch_id))


@wege.post("/versuche/{versuch_id}/pruefberichte", tags=["Prüfberichte"])
def pruefbericht_erstellen(
    umgebung: Umgebung, person: Pruefend, versuch_id: int
) -> m.Pruefberichte:
    """Erstellt eine neue Fassung als Entwurf. Rolle: pruefen.

    Zu fertigen Dauerläufen geschieht das von selbst. Von Hand braucht es das für einen
    abgebrochenen Lauf, einen Zwischenstand oder nach einer neuen Vorlage.
    """
    with _berichtsfehler():
        fassung = erstelle(umgebung.sitzungen, umgebung.speicher, versuch_id, wer=person.wer)
    _neu_oder_409(fassung.neu, fassung.nummer)
    return _berichte(umgebung, Reihe("versuch", versuch_id))


@wege.get("/pruefberichte/{bericht_id}/pdf", tags=["Prüfberichte"])
def pruefbericht_pdf(umgebung: Umgebung, s: Lesend, bericht_id: int) -> Response:
    """Der freigegebene Bericht, sonst der Entwurf. Zu einem Lauf oder zu einem Vergleich."""
    bericht, name = oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
    inhalt = oder_404(umgebung.speicher.lies(pdf_schluessel(bericht)), "Das PDF im Speicher")
    zusatz = "" if bericht.freigegeben_am else "-entwurf"
    return _pdf(f"{name}-{bericht.nummer}{zusatz}.pdf", inhalt)


@wege.post("/pruefberichte/{bericht_id}/freigabe", tags=["Prüfberichte"])
def pruefbericht_freigeben(
    umgebung: Umgebung,
    person: Fachlich,
    s: Lesend,
    bericht_id: int,
    angaben: m.PruefberichtFreigabe,
) -> m.Pruefberichte:
    """Gibt die jüngste Fassung frei. Rolle: fachverantwortung.

    Der Name der Person und die Zeit stehen danach im PDF.
    """
    bericht, _ = oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
    reihe = reihe_von(bericht)
    bemerkung = (angaben.bemerkung or "").strip() or None
    with _berichtsfehler():
        bericht_gib_frei(umgebung.sitzungen, umgebung.speicher, bericht_id, person.wer, bemerkung)
    return _berichte(umgebung, reihe)


@wege.post("/pruefberichte/{bericht_id}/weitergaben", tags=["Prüfberichte"])
def weitergabe_festhalten(
    umgebung: Umgebung, person: Weitergebend, s: Lesend, bericht_id: int, angaben: m.WeitergabeEin
) -> m.Pruefberichte:
    """Hält fest, dass ein Kunde diese Fassung bekommen hat oder nicht braucht.

    Rolle: pruefen oder fachverantwortung. Verschickt wird hier nichts.
    """
    bericht, _ = oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
    reihe = reihe_von(bericht)
    with _berichtsfehler():
        halte_fest(
            umgebung.sitzungen,
            bericht_id,
            angaben.empfaenger,
            person.wer,
            art=angaben.art,
            am=angaben.am,
            bemerkung=angaben.bemerkung,
        )
    return _berichte(umgebung, reihe)


@wege.get("/kunden", tags=["Prüfberichte"])
def kunden(s: Lesend) -> list[str]:
    """Wer schon einmal einen Bericht bekommen hat, als Vorschlag beim Eintragen."""
    return bekannte_kunden(s)


@wege.get("/vergleich/pdf", tags=["Vergleiche"])
def vergleich_pdf(
    umgebung: Umgebung,
    person: Angemeldet,
    versuch_id: Annotated[list[int], Query(min_length=MINDESTENS, max_length=HOECHSTENS)],
) -> Response:
    """Mehrere Dauerläufe nebeneinander, der zuerst genannte ist der Bezug.

    Entsteht bei jedem Abruf neu und wird nicht abgelegt. Eine Freigabe gibt es nicht.
    """
    with _berichtsfehler():
        return _pdf(*erstelle_vergleich(umgebung.sitzungen, versuch_id, wer=person.name))


@wege.get("/vergleiche", tags=["Vergleiche"])
def vergleiche(s: Lesend) -> list[m.VergleichAus]:
    """Die als Bericht abgelegten Vergleiche, der jüngste zuerst."""
    return abfragen.vergleiche(s)


@wege.post("/vergleiche", tags=["Vergleiche"])
def vergleich_ablegen(
    umgebung: Umgebung, person: Pruefend, angaben: m.VergleichEin
) -> m.VergleichAbgelegt:
    """Legt einen Vergleich als Bericht ab, als Entwurf. Rolle: pruefen.

    Zu jedem Lauf muss der heutige Prüfbericht freigegeben sein. Gibt es den Vergleich
    schon, bekommt er bei geänderten Daten eine neue Fassung statt einer neuen Nummer.
    """
    with _berichtsfehler():
        abgelegt = lege_vergleich_ab(
            umgebung.sitzungen, umgebung.speicher, angaben.versuch_ids, wer=person.wer
        )
    return m.VergleichAbgelegt(id=abgelegt.vergleich_id, neu=abgelegt.neu)


@wege.get("/vergleiche/{vergleich_id}", tags=["Vergleiche"])
def vergleich(s: Lesend, vergleich_id: int) -> m.VergleichAus:
    return oder_404(next(iter(abfragen.vergleiche(s, vergleich_id)), None), "Den Vergleich")


@wege.get("/vergleiche/{vergleich_id}/pruefberichte", tags=["Vergleiche"])
def vergleichsberichte(umgebung: Umgebung, vergleich_id: int) -> m.Pruefberichte:
    """Alle Fassungen des Vergleichsberichts, die jüngste zuerst."""
    return _berichte(umgebung, Reihe("vergleich", vergleich_id))


@wege.post("/vergleiche/{vergleich_id}/pruefberichte", tags=["Vergleiche"])
def vergleichsbericht_erstellen(
    umgebung: Umgebung, person: Pruefend, vergleich_id: int
) -> m.Pruefberichte:
    """Erstellt eine neue Fassung als Entwurf. Rolle: pruefen. Von selbst geschieht das nie."""
    with _berichtsfehler():
        fassung = erstelle_zum_vergleich(
            umgebung.sitzungen, umgebung.speicher, vergleich_id, wer=person.wer
        )
    _neu_oder_409(fassung.neu, fassung.nummer)
    return _berichte(umgebung, Reihe("vergleich", vergleich_id))
