"""Messdateien: Liste, Kennwerte, Original, und was sie neu anstösst."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse

from pruefdaten_datenbank.modelle import Datei
from pruefdaten_plattform import dateiname, schluessel_vorschau
from pruefdaten_plattform.verarbeiten import stosse_an, stosse_quarantaene_an
from pruefdaten_plattform.verbuchen import hole_zurueck
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import dateien as abfragen
from pruefdaten_schnittstelle.abfragen import kennwerte as werte
from pruefdaten_schnittstelle.abhaengigkeiten import (
    Lesend,
    Pruefend,
    Umgebung,
    Verwaltend,
    oder_404,
)

wege = APIRouter()


@wege.get("/dateien", tags=["Dateien"])
def dateien(
    umgebung: Umgebung,
    s: Lesend,
    status: Annotated[list[str] | None, Query()] = None,
    pruefstand: Annotated[list[str] | None, Query()] = None,
    versuch_id: int | None = None,
    suche: str | None = None,
    seite: Annotated[int, Query(ge=1)] = 1,
    je_seite: Annotated[int, Query(ge=1, le=200)] = 50,
) -> m.Dateiliste:
    """status: Status der Buchführung, dazu «fehlgeschlagen» und «geloescht».

    status und pruefstand dürfen mehrfach stehen: Dann gilt jeder der Werte.
    """
    return abfragen.dateien(
        s,
        umgebung.speicher,
        status=status or (),
        pruefstand=pruefstand or (),
        versuch_id=versuch_id,
        suche=suche,
        seite=seite,
        je_seite=je_seite,
    )


@wege.get("/dateien/{datei_id}", tags=["Dateien"])
def datei(umgebung: Umgebung, s: Lesend, datei_id: int) -> m.Dateidetail:
    return oder_404(abfragen.datei(s, umgebung.speicher, datei_id), "Die Datei")


@wege.get("/dateien/{datei_id}/kennwerte", tags=["Dateien"])
def kennwerte(
    s: Lesend, datei_id: int, fassung: int | None = None, version: str | None = None
) -> m.KennwerteAus:
    """Ohne Angaben: gültige Fassung in der zuletzt freigegebenen Version."""
    return oder_404(werte.kennwerte(s, datei_id, fassung, version), "Kennwerte zu dieser Auswahl")


@wege.get("/dateien/{datei_id}/kollektiv", tags=["Dateien"])
def kollektiv(
    s: Lesend,
    datei_id: int,
    signal: str = "kraft_ist",
    fassung: int | None = None,
    version: str | None = None,
) -> m.KollektivAus:
    return oder_404(
        werte.kollektiv_der_datei(s, datei_id, signal, fassung, version),
        "Ein Kollektiv zu dieser Auswahl",
    )


@wege.get(
    "/dateien/{datei_id}/vorschau", tags=["Dateien"], responses={200: {"model": m.Messvorschau}}
)
def vorschau(umgebung: Umgebung, s: Lesend, datei_id: int, fassung: int | None = None) -> Response:
    """Hüllkurve je Kanal als JSON, wie die Auswertung sie abgelegt hat."""
    datei_, fassung_ = oder_404(abfragen.fassung(s, datei_id, fassung), "Die Fassung")
    inhalt = umgebung.speicher.lies(schluessel_vorschau(datei_.schluessel, fassung_.nummer))
    return Response(
        oder_404(inhalt, "Eine Vorschau zu dieser Fassung"), media_type="application/json"
    )


@wege.get("/dateien/{datei_id}/original", tags=["Dateien"])
def original(
    umgebung: Umgebung, s: Lesend, datei_id: int, fassung: int | None = None
) -> StreamingResponse:
    """Die Messdatei, wie sie vom Messrechner kam."""
    datei_, fassung_ = oder_404(abfragen.fassung(s, datei_id, fassung), "Die Fassung")
    name = dateiname(datei_.schluessel)
    return StreamingResponse(
        umgebung.speicher.stuecke(datei_.schluessel, fassung_.speicher_fassung),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Content-Length": str(fassung_.groesse_byte),
            "X-Pruefsumme-SHA256": fassung_.sha256,
        },
    )


@wege.post("/dateien/{datei_id}/anstoss", tags=["Dateien"])
def anstoss(umgebung: Umgebung, person: Pruefend, s: Lesend, datei_id: int) -> m.Dateidetail:
    """Lässt eine Datei noch einmal verarbeiten. Rolle: pruefen.

    Möglich für Dateien in der Quarantäne und für solche mit vermerktem Fehler.
    """
    gebucht = oder_404(s.get(Datei, datei_id), "Die Datei")
    if gebucht.deleted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Die Datei fehlt im Speicher")
    if gebucht.status != "quarantaene" and gebucht.fehler is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Neu anstossen lässt sich nur eine Datei in der Quarantäne oder mit Fehler",
        )
    stosse_an(umgebung.sitzungen, datei_id, wer=person.wer)
    s.expire_all()
    return oder_404(abfragen.datei(s, umgebung.speicher, datei_id), "Die Datei")


@wege.post("/dateien/{datei_id}/zurueckholen", tags=["Dateien"])
def zurueckholen(umgebung: Umgebung, person: Verwaltend, s: Lesend, datei_id: int) -> m.Dateidetail:
    """Holt eine Datei zurück, die im Speicher nur einen Löschvermerk hat. Rolle: verwaltung."""
    gebucht = oder_404(s.get(Datei, datei_id), "Die Datei")
    if not gebucht.deleted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Die Datei liegt im Speicher")
    try:
        hole_zurueck(umgebung.zugriff, gebucht.schluessel, wer=person.wer)
    except LookupError as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    s.expire_all()
    return oder_404(abfragen.datei(s, umgebung.speicher, datei_id), "Die Datei")


@wege.post("/quarantaene/anstoss", tags=["Dateien"])
def quarantaene_anstoss(umgebung: Umgebung, person: Pruefend) -> m.Angestossen:
    """Lässt jede Datei in der Quarantäne noch einmal verarbeiten. Rolle: pruefen."""
    return m.Angestossen(dateien=stosse_quarantaene_an(umgebung.sitzungen, wer=person.wer))
