"""Eingang: nimmt die Meldungen des Objektspeichers entgegen und stösst das Verbuchen an.

  POST /ereignis   Meldung des Speichers über neue Objekte
  GET  /           Lebenszeichen

Die Meldung nennt nur Bucket und Schlüssel. Was verbucht wird, liest die Plattform selbst
aus dem Speicher. Eine erfundene Meldung kann deshalb nichts in die Buchführung bringen,
was nicht im Speicher liegt.

Gemeldet werden neue Messdateien unter rohdaten/ und neue Berichte des Übergabedienstes
unter berichte/. Beides wird verbucht. Neue Lebenszeichen und Meldungen liegen gebliebener
Messungen verbucht niemand, der Eingang reicht nur weiter, dass es sie gibt: So sieht die
Oberfläche sie sofort.

Scheitert das Verbuchen, antwortet der Eingang mit einem Fehler. Der Speicher stellt die
Meldung dann erneut zu. Geht sie trotzdem verloren, findet der Abgleich die Datei oder den
Bericht.
"""

from collections.abc import Callable
from typing import Any
from urllib.parse import unquote_plus

from fastapi import APIRouter, Body, FastAPI, Response

from pruefdaten_plattform import BERICHTE, LEBENSZEICHEN, MELDUNGEN, ROHDATEN

# Die Vorsätze, für die der Speicher den Eingang benachrichtigt
VORSAETZE = (ROHDATEN, BERICHTE, LEBENSZEICHEN, MELDUNGEN)


def schluessel_aus(meldung: dict[str, Any], bucket: str, vorsatz: str = ROHDATEN) -> list[str]:
    """Die gemeldeten Schlüssel dieses Buckets unter dem Vorsatz, ohne Wiederholungen."""
    gefunden: list[str] = []
    for eintrag in meldung.get("Records") or []:
        try:
            s3 = eintrag["s3"]
            gemeldet, roh = s3["bucket"]["name"], s3["object"]["key"]
        except KeyError, TypeError:
            continue
        schluessel = unquote_plus(str(roh))  # der Speicher meldet den Schlüssel kodiert
        if (
            gemeldet == bucket
            and schluessel.startswith(f"{vorsatz}/")
            and schluessel not in gefunden
        ):
            gefunden.append(schluessel)
    return gefunden


def wege(
    bucket: str,
    verbuche: Callable[[str], object],
    verbuche_bericht: Callable[[str], object] | None = None,
    melde: Callable[[str], object] | None = None,
) -> APIRouter:
    """Die Wege des Eingangs. verbuche bringt die Buchführung für einen Schlüssel auf Stand,
    verbuche_bericht trägt einen Bericht des Übergabedienstes ein, melde sagt der
    Oberfläche, dass sich etwas im Speicher geändert hat: «lebenszeichen» oder «meldungen»."""
    router = APIRouter(tags=["Eingang"])

    @router.post("/ereignis")
    def ereignis(meldung: dict[str, Any] = Body()) -> dict[str, list[str]]:  # noqa: B008
        schluessel = schluessel_aus(meldung, bucket)
        for einer in schluessel:
            verbuche(einer)
        berichte: list[str] = []
        if verbuche_bericht is not None:
            berichte = schluessel_aus(meldung, bucket, BERICHTE)
            for bericht in berichte:
                verbuche_bericht(bericht)
        if melde is not None:
            for vorsatz in (LEBENSZEICHEN, MELDUNGEN):
                if schluessel_aus(meldung, bucket, vorsatz):
                    melde(vorsatz)
        return {"verbucht": schluessel, "berichte": berichte}

    # Der Speicher prüft beim Start, ob sein Ziel erreichbar ist
    @router.api_route("/ereignis", methods=["GET", "HEAD"], include_in_schema=False)
    @router.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def lebenszeichen() -> Response:
        return Response(content="{}", media_type="application/json")

    return router


def anwendung(
    bucket: str,
    verbuche: Callable[[str], object],
    verbuche_bericht: Callable[[str], object] | None = None,
    melde: Callable[[str], object] | None = None,
) -> FastAPI:
    """Der Eingang als eigener Dienst, ohne die Schnittstelle für die Oberfläche."""
    app = FastAPI(title="pruefdaten: Eingang", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(wege(bucket, verbuche, verbuche_bericht, melde))
    return app
