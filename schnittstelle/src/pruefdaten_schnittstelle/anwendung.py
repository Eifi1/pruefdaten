"""Die Wege der Schnittstelle.

Lesen darf jede angemeldete Person. Was etwas auslöst, nennt die Rolle, die es braucht.
Der Eingang für die Meldungen des Speichers hängt mit an dieser Anwendung. Er braucht
keine Anmeldung: Eine Meldung stösst nur an, verbucht wird der Stand des Speichers.
"""

import functools
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.modelle import Datei
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform import eingang, schluessel_entscheid, schluessel_vorschau
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.verarbeiten import stosse_an
from pruefdaten_plattform.verbuchen import abgleich, verbuche
from pruefdaten_schnittstelle import abfragen
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.zugang import (
    FACHVERANTWORTUNG,
    PRUEFEN,
    VERWALTUNG,
    Person,
    anmeldung,
    pruefe_rolle,
)

type Sitzungen = sessionmaker[Session]


def _oder_404[T](gefunden: T | None, was: str) -> T:
    if gefunden is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{was} gibt es nicht")
    return gefunden


def anwendung(
    sitzungen: Sitzungen, speicher: Speicher, bucket: str, personen: dict[str, Person]
) -> FastAPI:
    app = FastAPI(
        title="pruefdaten: Schnittstelle",
        description="Buchführung und Kennwerte der Messdateien für die Oberfläche",
        version="1",
    )
    app.include_router(eingang.wege(bucket, functools.partial(verbuche, sitzungen, speicher)))

    def sitzung() -> Iterator[Session]:
        with sitzungen() as offen:
            yield offen

    Lesend = Annotated[Session, Depends(sitzung)]
    Angemeldet = Annotated[Person, Depends(anmeldung(personen))]

    def mit_rolle(rolle: str) -> Callable[[Person], Person]:
        def person(angemeldet: Angemeldet) -> Person:
            pruefe_rolle(angemeldet, rolle)
            return angemeldet

        return person

    Pruefend = Annotated[Person, Depends(mit_rolle(PRUEFEN))]
    Fachlich = Annotated[Person, Depends(mit_rolle(FACHVERANTWORTUNG))]
    Verwaltend = Annotated[Person, Depends(mit_rolle(VERWALTUNG))]

    api = APIRouter(prefix="/api", dependencies=[Depends(anmeldung(personen))])

    @api.get("/ich", tags=["Anmeldung"])
    def ich(person: Angemeldet) -> m.Ich:
        return m.Ich(name=person.name, rollen=sorted(person.rollen))

    # --- Stand ---------------------------------------------------------------------------

    @api.get("/stand", tags=["Stand"])
    def stand(s: Lesend) -> m.Stand:
        return abfragen.stand(s, speicher)

    @api.get("/abgleiche", tags=["Stand"])
    def abgleiche(
        s: Lesend, anzahl: Annotated[int, Query(ge=1, le=200)] = 20
    ) -> list[m.AbgleichAus]:
        return abfragen.abgleiche(s, anzahl)

    @api.post("/abgleiche", tags=["Stand"])
    def abgleich_jetzt(person: Verwaltend, s: Lesend) -> m.AbgleichAus:
        """Gleicht jetzt ab, ohne auf den Zeitplan zu warten. Rolle: verwaltung."""
        abgleich(sitzungen, speicher, wer=person.name)
        return abfragen.abgleiche(s, 1)[0]

    @api.get("/ueberwachung", tags=["Stand"])
    def ueberwachung(s: Lesend) -> m.Ueberwachung:
        """Die Grössen des Stands als einzelne Zahlen, für die Überwachung der IT."""
        return abfragen.ueberwachung(abfragen.stand(s, speicher))

    @api.post("/liegen-geblieben/entscheid", tags=["Stand"])
    def entscheid(person: Pruefend, angaben: m.Entscheid) -> list[m.LiegenGeblieben]:
        """Entscheidet über eine liegen gebliebene Messung. Rolle: pruefen.

        Der Entscheid liegt im Speicher. Der Übergabedienst führt ihn bei seinem nächsten
        Durchlauf aus: als abgebrochen übergeben oder lokal löschen.
        """
        offen = abfragen.liegen_geblieben(speicher)
        if not any((g.pruefstand, g.datei) == (angaben.pruefstand, angaben.datei) for g in offen):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Diese Meldung gibt es nicht (mehr)")
        speicher.schreibe(
            schluessel_entscheid(angaben.pruefstand, angaben.datei),
            json.dumps(
                {
                    "entscheid": angaben.entscheid,
                    "wer": person.name,
                    "zeit": datetime.now(UTC).isoformat(),
                }
            ).encode(),
        )
        return abfragen.liegen_geblieben(speicher)

    @api.get("/pruefstaende", tags=["Stand"])
    def pruefstaende(s: Lesend) -> list[m.PruefstandAus]:
        return abfragen.pruefstaende(s)

    # --- Dateien -------------------------------------------------------------------------

    @api.get("/dateien", tags=["Dateien"])
    def dateien(
        s: Lesend,
        status: str | None = None,
        pruefstand: str | None = None,
        versuch_id: int | None = None,
        suche: str | None = None,
        seite: Annotated[int, Query(ge=1)] = 1,
        je_seite: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> m.Dateiliste:
        """status: ein Status der Buchführung, dazu «fehlgeschlagen» und «geloescht»."""
        return abfragen.dateien(
            s,
            status=status,
            pruefstand=pruefstand,
            versuch_id=versuch_id,
            suche=suche,
            seite=seite,
            je_seite=je_seite,
        )

    @api.get("/dateien/{datei_id}", tags=["Dateien"])
    def datei(s: Lesend, datei_id: int) -> m.Dateidetail:
        return _oder_404(abfragen.datei(s, speicher, datei_id), "Die Datei")

    @api.get("/dateien/{datei_id}/kennwerte", tags=["Dateien"])
    def kennwerte(
        s: Lesend, datei_id: int, fassung: int | None = None, version: str | None = None
    ) -> m.KennwerteAus:
        """Ohne Angaben: gültige Fassung in der zuletzt freigegebenen Version."""
        return _oder_404(
            abfragen.kennwerte(s, datei_id, fassung, version), "Kennwerte zu dieser Auswahl"
        )

    @api.get("/dateien/{datei_id}/kollektiv", tags=["Dateien"])
    def kollektiv(
        s: Lesend,
        datei_id: int,
        signal: str = "kraft_ist",
        fassung: int | None = None,
        version: str | None = None,
    ) -> m.KollektivAus:
        return _oder_404(
            abfragen.kollektiv_der_datei(s, datei_id, signal, fassung, version),
            "Ein Kollektiv zu dieser Auswahl",
        )

    @api.get("/dateien/{datei_id}/vorschau", tags=["Dateien"])
    def vorschau(s: Lesend, datei_id: int, fassung: int | None = None) -> Response:
        """Hüllkurve je Kanal als JSON, wie die Auswertung sie abgelegt hat."""
        datei_, fassung_ = _oder_404(abfragen.fassung(s, datei_id, fassung), "Die Fassung")
        inhalt = speicher.lies(schluessel_vorschau(datei_.schluessel, fassung_.nummer))
        return Response(
            _oder_404(inhalt, "Eine Vorschau zu dieser Fassung"), media_type="application/json"
        )

    @api.get("/dateien/{datei_id}/original", tags=["Dateien"])
    def original(s: Lesend, datei_id: int, fassung: int | None = None) -> StreamingResponse:
        """Die Messdatei, wie sie vom Messrechner kam."""
        datei_, fassung_ = _oder_404(abfragen.fassung(s, datei_id, fassung), "Die Fassung")
        name = datei_.schluessel.rsplit("/", 1)[-1]
        return StreamingResponse(
            speicher.stuecke(datei_.schluessel, fassung_.speicher_fassung),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "Content-Length": str(fassung_.groesse_byte),
                "X-Pruefsumme-SHA256": fassung_.sha256,
            },
        )

    @api.post("/dateien/{datei_id}/anstoss", tags=["Dateien"])
    def anstoss(person: Pruefend, s: Lesend, datei_id: int) -> m.Dateidetail:
        """Lässt eine Datei noch einmal verarbeiten. Rolle: pruefen.

        Möglich für Dateien in der Quarantäne und für solche mit vermerktem Fehler.
        """
        gebucht = _oder_404(s.get(Datei, datei_id), "Die Datei")
        if gebucht.deleted:
            raise HTTPException(status.HTTP_409_CONFLICT, "Die Datei fehlt im Speicher")
        if gebucht.status != "quarantaene" and gebucht.fehler is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Neu anstossen lässt sich nur eine Datei in der Quarantäne oder mit Fehler",
            )
        stosse_an(sitzungen, datei_id, wer=person.name)
        s.expire_all()
        return _oder_404(abfragen.datei(s, speicher, datei_id), "Die Datei")

    # --- Versuche ------------------------------------------------------------------------

    @api.get("/versuche", tags=["Versuche"])
    def versuche(s: Lesend) -> list[m.VersuchZeile]:
        return abfragen.versuche(s)

    @api.get("/versuche/{versuch_id}/verlauf", tags=["Versuche"])
    def verlauf(s: Lesend, versuch_id: int) -> m.Verlauf:
        """Kennwerte je Lastzyklus, wie das Labor sie sieht."""
        return _oder_404(abfragen.verlauf(s, versuch_id), "Den Versuch")

    @api.get("/versuche/{versuch_id}/kollektiv", tags=["Versuche"])
    def kollektiv_des_versuchs(
        s: Lesend, versuch_id: int, signal: str = "kraft_ist"
    ) -> m.KollektivAus:
        """Die Kollektive aller Lastzyklen zusammengezählt."""
        return _oder_404(
            abfragen.kollektiv_des_versuchs(s, versuch_id, signal), "Ein Kollektiv zu diesem Signal"
        )

    # --- Rechenvorschriften --------------------------------------------------------------

    @api.get("/rechenvorschriften", tags=["Rechenvorschriften"])
    def rechenvorschriften(s: Lesend) -> m.Rechenvorschriften:
        return abfragen.rechenvorschriften(s)

    @api.post("/rechenvorschriften/{version}/freigabe", tags=["Rechenvorschriften"])
    def freigabe(
        person: Fachlich, s: Lesend, version: str, angaben: m.Freigabe
    ) -> m.Rechenvorschriften:
        """Gibt eine Version frei. Rolle: fachverantwortung.

        Freigeben lässt sich nur eine Version, mit der schon gerechnet wurde.
        """
        bekannt = s.scalars(select(Vorschrift).where(Vorschrift.version == version)).one_or_none()
        _oder_404(bekannt, f"Die Version {version}")
        if not gib_frei(sitzungen, version, person.name, bemerkung=angaben.bemerkung):
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Version {version} ist schon freigegeben"
            )
        s.expire_all()
        return abfragen.rechenvorschriften(s)

    # --- Regeln --------------------------------------------------------------------------

    @api.get("/regeln", tags=["Regeln"])
    def regeln() -> m.Regeln:
        return abfragen.regelwerk()

    app.include_router(api)
    return app


def beschreibung(app: FastAPI) -> dict[str, Any]:
    """Die Beschreibung der Schnittstelle, aus der die Typen der Oberfläche entstehen."""
    return app.openapi()
