"""Eingang: nimmt die Meldungen des Objektspeichers entgegen und stösst das Verbuchen an.

  POST /ereignis   Meldung des Speichers über neue Objekte
  GET  /           Lebenszeichen

Die Meldung nennt nur Bucket und Schlüssel. Was verbucht wird, liest die Plattform selbst
aus dem Speicher. Eine erfundene Meldung kann deshalb nichts in die Buchführung bringen,
was nicht im Speicher liegt.

Scheitert das Verbuchen, antwortet der Eingang mit einem Fehler. Der Speicher stellt die
Meldung dann erneut zu. Geht sie trotzdem verloren, findet der Abgleich die Datei.
"""

from collections.abc import Callable
from typing import Any
from urllib.parse import unquote_plus

from fastapi import Body, FastAPI, Response

from pruefdaten_plattform import ROHDATEN


def schluessel_aus(meldung: dict[str, Any], bucket: str) -> list[str]:
    """Die Schlüssel der gemeldeten Messdateien dieses Buckets, ohne Wiederholungen."""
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
            and schluessel.startswith(f"{ROHDATEN}/")
            and schluessel not in gefunden
        ):
            gefunden.append(schluessel)
    return gefunden


def anwendung(bucket: str, verbuche: Callable[[str], object]) -> FastAPI:
    """verbuche bringt die Buchführung für einen Schlüssel auf den Stand des Speichers."""
    app = FastAPI(title="pruefdaten: Eingang", docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/ereignis")
    def ereignis(meldung: dict[str, Any] = Body()) -> dict[str, list[str]]:  # noqa: B008
        schluessel = schluessel_aus(meldung, bucket)
        for einer in schluessel:
            verbuche(einer)
        return {"verbucht": schluessel}

    # Der Speicher prüft beim Start, ob sein Ziel erreichbar ist
    @app.api_route("/ereignis", methods=["GET", "HEAD"])
    @app.api_route("/", methods=["GET", "HEAD"])
    def lebenszeichen() -> Response:
        return Response(content="{}", media_type="application/json")

    return app
