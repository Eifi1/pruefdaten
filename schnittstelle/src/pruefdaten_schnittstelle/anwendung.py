"""Die Wege der Schnittstelle.

Lesen darf jede angemeldete Person. Was etwas auslöst, nennt die Rolle, die es braucht.
Der Eingang für die Meldungen des Speichers hängt mit an dieser Anwendung. Er braucht
keine Anmeldung: Eine Meldung stösst nur an, verbucht wird der Stand des Speichers.
"""

import asyncio
import functools
import json
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from pruefdaten_datenbank.aenderungen import VERBUNDEN, hoere, melde
from pruefdaten_datenbank.modelle import Datei, Regel
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform import eingang, schluessel_entscheid, schluessel_vorschau
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.pflege import GrenzWerte, pflege_versuch, setze_grenze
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
from pruefdaten_plattform.regelpflege import Ungueltig, schlage_vor, verwirf
from pruefdaten_plattform.regelpflege import gib_frei as regel_gib_frei
from pruefdaten_plattform.regelpflege import vorschau as regel_vorschau_lesen
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_plattform.verarbeiten import stosse_an, stosse_quarantaene_an
from pruefdaten_plattform.verbuchen import abgleich, hole_zurueck, verbuche
from pruefdaten_schnittstelle import abfragen, lokal
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.live import Quelle, Verteiler
from pruefdaten_schnittstelle.profillauf import GRENZEN
from pruefdaten_schnittstelle.zugang import (
    FACHVERANTWORTUNG,
    LESEN,
    PRUEFEN,
    VERWALTUNG,
    Person,
    Verfahren,
    anmeldung,
    mit_rolle,
)

type Sitzungen = sessionmaker[Session]


def _oder_404[T](gefunden: T | None, was: str) -> T:
    if gefunden is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{was} gibt es nicht")
    return gefunden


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


# So lange wartet die Oberfläche, bevor sie nach einem Abbruch neu verbindet
WIEDER_VERBINDEN_MS = 3000


def anwendung(
    sitzungen: Sitzungen,
    speicher: Speicher,
    bucket: str,
    verfahren: Verfahren,
    aenderungen: Quelle | None = None,
) -> FastAPI:
    """Die Schnittstelle. aenderungen ersetzt in Tests das Hören auf die Datenbank."""
    app = FastAPI(
        title="pruefdaten: Schnittstelle",
        description="Buchführung und Kennwerte der Messdateien für die Oberfläche",
        version="1",
    )
    app.include_router(
        eingang.wege(
            bucket,
            functools.partial(verbuche, sitzungen, speicher),
            functools.partial(verbuche_bericht, sitzungen, speicher),
            functools.partial(melde, sitzungen),
        )
    )
    verteiler = Verteiler(
        aenderungen
        or (lambda: hoere(sitzungen.kw["bind"].url.render_as_string(hide_password=False)))
    )

    def sitzung() -> Iterator[Session]:
        with sitzungen() as offen:
            yield offen

    Lesend = Annotated[Session, Depends(sitzung)]
    angemeldet = anmeldung(verfahren)
    Angemeldet = Annotated[Person, Depends(angemeldet)]

    def als(*rollen: str) -> Callable[[Person], Person]:
        """Wer eine dieser Rollen hat. Mit ihr handelt die Person dann auch."""

        def person(wer: Angemeldet) -> Person:
            return mit_rolle(wer, *rollen)

        return person

    Pruefend = Annotated[Person, Depends(als(PRUEFEN))]
    # Berichte gehen von beiden Seiten hinaus, vom Labor und von der Fachverantwortung
    Weitergebend = Annotated[Person, Depends(als(PRUEFEN, FACHVERANTWORTUNG))]
    # Regeln vorschlagen: Prüfen sieht die Dateien, die keine Regel lesen kann
    Vorschlagend = Annotated[Person, Depends(als(PRUEFEN, FACHVERANTWORTUNG))]
    Fachlich = Annotated[Person, Depends(als(FACHVERANTWORTUNG))]
    Verwaltend = Annotated[Person, Depends(als(VERWALTUNG))]

    # --- Anmeldung -----------------------------------------------------------------------

    # Diese Wege brauchen keine Rolle: Wer sich anmelden will oder keine hat, soll sehen,
    # woran es liegt
    vorab = APIRouter(prefix="/api", tags=["Anmeldung"])

    @vorab.get("/anmeldung")
    def wie_anmelden(anfrage: Request) -> m.Anmeldung:
        """Wie sich die Oberfläche anmeldet. Der einzige Weg ohne Anmeldung."""
        # Die Zugänge der erfundenen Personen bekommt nur, wer auf diesem Rechner sitzt
        von_hier = lokal.von_diesem_rechner(anfrage.client.host if anfrage.client else None)
        return m.Anmeldung(
            art=verfahren.art,
            aussteller=verfahren.aussteller,
            client=verfahren.client,
            umfang=verfahren.umfang,
            personen=[
                m.LokalePerson(name=p.name, rollen=sorted(p.rollen), zugang=zugang)
                for zugang, p in (verfahren.personen or {}).items()
                if von_hier
            ],
        )

    @vorab.get("/ich")
    def ich(person: Angemeldet) -> m.Ich:
        """Wer angemeldet ist, und warum die Person darf, was sie darf."""
        zuordnung = verfahren.zuordnung or {}
        return m.Ich(
            name=person.name,
            kennung=person.kennung,
            rollen=sorted(person.rollen),
            gruppen=[m.Gruppe(name=g, rolle=zuordnung.get(g)) for g in person.gruppen],
            gilt_bis=person.gilt_bis,
            aussteller=verfahren.aussteller,
        )

    @vorab.get("/ich/handlungen")
    def eigene_handlungen(person: Angemeldet, s: Lesend) -> list[m.Handlung]:
        """Was unter der eigenen Kennung festgehalten ist, das Jüngste zuerst."""
        return abfragen.handlungen(s, person.kennung)

    app.include_router(vorab)
    api = APIRouter(prefix="/api", dependencies=[Depends(als(LESEN))])

    # --- Stand ---------------------------------------------------------------------------

    @api.get("/stand", tags=["Stand"])
    def stand(s: Lesend) -> m.Stand:
        return abfragen.stand(s, speicher)

    @api.get("/aenderungen", tags=["Stand"], response_class=EventSourceResponse)
    async def aenderungen_live(person: Angemeldet) -> AsyncIterator[ServerSentEvent]:
        """Meldet jede Änderung der Buchführung als Server-Sent Event, solange der Strom offen ist.

        Zuerst kommt «bereit», sobald die Schnittstelle auf die Datenbank hört, danach je
        Änderung «aenderung» mit der Tabelle. Nach «bereit» liest die Oberfläche alles neu:
        Was davor geschah, hat sie nicht gehört. Bricht die Verbindung zur Datenbank ab, kommt
        nach dem Neuverbinden wieder «bereit».

        Der Strom endet mit dem Zugang der Person: Ein entzogenes Recht wirkt auch hier. Die
        Oberfläche verbindet dann mit dem erneuerten Zugang neu.
        """
        async with verteiler.abonniere() as schlange:
            while True:
                rest = (
                    (person.gilt_bis - datetime.now(UTC)).total_seconds()
                    if person.gilt_bis
                    else None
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

    @api.get("/abgleiche", tags=["Stand"])
    def abgleiche(
        s: Lesend, anzahl: Annotated[int, Query(ge=1, le=200)] = 20
    ) -> list[m.AbgleichAus]:
        return abfragen.abgleiche(s, anzahl)

    @api.post("/abgleiche", tags=["Stand"])
    def abgleich_jetzt(person: Verwaltend, s: Lesend) -> m.AbgleichAus:
        """Gleicht jetzt ab, ohne auf den Zeitplan zu warten. Rolle: verwaltung."""
        abgleich(sitzungen, speicher, wer=person.wer)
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
                    "kennung": person.kennung,
                    "zeit": datetime.now(UTC).isoformat(),
                }
            ).encode(),
        )
        return abfragen.liegen_geblieben(speicher)

    @api.get("/profillaeufe", tags=["Stand"])
    def profillaeufe(s: Lesend) -> m.Profillaeufe:
        """Wie jeder Dauerlauf steht, mit den Grenzen der Regelgüte."""
        return abfragen.alle_profillaeufe(s, speicher)

    @api.get("/pruefstaende", tags=["Stand"])
    def pruefstaende(s: Lesend) -> list[m.PruefstandAus]:
        return abfragen.pruefstaende(s)

    # --- Dateien -------------------------------------------------------------------------

    @api.get("/dateien", tags=["Dateien"])
    def dateien(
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
            speicher,
            status=status or (),
            pruefstand=pruefstand or (),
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
        stosse_an(sitzungen, datei_id, wer=person.wer)
        s.expire_all()
        return _oder_404(abfragen.datei(s, speicher, datei_id), "Die Datei")

    @api.post("/dateien/{datei_id}/zurueckholen", tags=["Dateien"])
    def zurueckholen(person: Verwaltend, s: Lesend, datei_id: int) -> m.Dateidetail:
        """Holt eine Datei zurück, die im Speicher nur einen Löschvermerk hat. Rolle: verwaltung."""
        gebucht = _oder_404(s.get(Datei, datei_id), "Die Datei")
        if not gebucht.deleted:
            raise HTTPException(status.HTTP_409_CONFLICT, "Die Datei liegt im Speicher")
        try:
            hole_zurueck(sitzungen, speicher, gebucht.schluessel, wer=person.wer)
        except LookupError as fehler:
            raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
        s.expire_all()
        return _oder_404(abfragen.datei(s, speicher, datei_id), "Die Datei")

    @api.post("/quarantaene/anstoss", tags=["Dateien"])
    def quarantaene_anstoss(person: Pruefend) -> m.Angestossen:
        """Lässt jede Datei in der Quarantäne noch einmal verarbeiten. Rolle: pruefen."""
        return m.Angestossen(dateien=stosse_quarantaene_an(sitzungen, wer=person.wer))

    # --- Versuche ------------------------------------------------------------------------

    @api.get("/versuche", tags=["Versuche"])
    def versuche(s: Lesend) -> list[m.VersuchZeile]:
        return abfragen.versuche(s)

    @api.patch("/versuche/{versuch_id}", tags=["Versuche"])
    def versuch_pflegen(
        person: Pruefend, s: Lesend, versuch_id: int, angaben: m.Stammdaten
    ) -> m.VersuchZeile:
        """Berichtigt Auftrag, Projekt, Prüfling oder geplante Länge. Rolle: pruefen.

        Nur genannte Felder ändern sich. Jede Änderung steht in /aenderungen.
        """
        try:
            pflege_versuch(
                sitzungen,
                versuch_id,
                person.wer,
                angaben.model_dump(include=angaben.model_fields_set),
            )
        except LookupError as fehler:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
        s.expire_all()
        return _oder_404(
            next(iter(abfragen.versuche(s, versuch_id)), None), f"Der Versuch {versuch_id}"
        )

    @api.get("/versuche/{versuch_id}/aenderungen", tags=["Versuche"])
    def versuch_aenderungen(s: Lesend, versuch_id: int) -> list[m.AenderungAus]:
        return abfragen.aenderungen(s, versuch_id)

    @api.put("/versuche/{versuch_id}/grenzen/{regelkreis}", tags=["Versuche"])
    def grenze_setzen(
        person: Fachlich, versuch_id: int, regelkreis: str, angaben: m.GrenzeEin
    ) -> list[m.AenderungAus]:
        """Eigene Grenze der Regelgüte für diesen Versuch. Rolle: fachverantwortung."""
        return _grenze(person, versuch_id, regelkreis, GrenzWerte(**angaben.model_dump()))

    @api.delete("/versuche/{versuch_id}/grenzen/{regelkreis}", tags=["Versuche"])
    def grenze_zuruecksetzen(
        person: Fachlich, versuch_id: int, regelkreis: str
    ) -> list[m.AenderungAus]:
        """Wieder die übliche Grenze aus dem Verzeichnis. Rolle: fachverantwortung."""
        return _grenze(person, versuch_id, regelkreis, None)

    def _grenze(
        person: Person, versuch_id: int, regelkreis: str, werte: GrenzWerte | None
    ) -> list[m.AenderungAus]:
        if regelkreis not in {g.regelkreis for g in GRENZEN}:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Den Regelkreis {regelkreis} gibt es nicht"
            )
        try:
            setze_grenze(sitzungen, versuch_id, regelkreis, person.wer, werte)
        except LookupError as fehler:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(fehler)) from fehler
        with sitzungen() as s:
            return abfragen.aenderungen(s, versuch_id)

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

    # --- Prüfberichte --------------------------------------------------------------------

    def _berichte(reihe: Reihe) -> m.Pruefberichte:
        was = "Den Versuch" if reihe.art == "versuch" else "Den Vergleich"
        with sitzungen() as s:
            return _oder_404(abfragen.pruefberichte(s, reihe), was)

    def _neu_oder_409(neu: bool, nummer: int) -> None:
        if not neu:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Fassung {nummer} zeigt schon den heutigen Stand"
            )

    @api.get("/versuche/{versuch_id}/pruefberichte", tags=["Prüfberichte"])
    def pruefberichte(versuch_id: int) -> m.Pruefberichte:
        """Alle Fassungen des Prüfberichts zu einem Dauerlauf, die jüngste zuerst."""
        return _berichte(Reihe("versuch", versuch_id))

    @api.post("/versuche/{versuch_id}/pruefberichte", tags=["Prüfberichte"])
    def pruefbericht_erstellen(person: Pruefend, versuch_id: int) -> m.Pruefberichte:
        """Erstellt eine neue Fassung als Entwurf. Rolle: pruefen.

        Zu fertigen Dauerläufen geschieht das von selbst. Von Hand braucht es das für einen
        abgebrochenen Lauf, einen Zwischenstand oder nach einer neuen Vorlage.
        """
        with _berichtsfehler():
            fassung = erstelle(sitzungen, speicher, versuch_id, wer=person.wer)
        _neu_oder_409(fassung.neu, fassung.nummer)
        return _berichte(Reihe("versuch", versuch_id))

    @api.get("/pruefberichte/{bericht_id}/pdf", tags=["Prüfberichte"])
    def pruefbericht_pdf(s: Lesend, bericht_id: int) -> Response:
        """Der freigegebene Bericht, sonst der Entwurf. Zu einem Lauf oder zu einem Vergleich."""
        bericht, name = _oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
        inhalt = _oder_404(speicher.lies(pdf_schluessel(bericht)), "Das PDF im Speicher")
        zusatz = "" if bericht.freigegeben_am else "-entwurf"
        return _pdf(f"{name}-{bericht.nummer}{zusatz}.pdf", inhalt)

    @api.post("/pruefberichte/{bericht_id}/freigabe", tags=["Prüfberichte"])
    def pruefbericht_freigeben(
        person: Fachlich, s: Lesend, bericht_id: int, angaben: m.PruefberichtFreigabe
    ) -> m.Pruefberichte:
        """Gibt die jüngste Fassung frei. Rolle: fachverantwortung.

        Der Name der Person und die Zeit stehen danach im PDF.
        """
        bericht, _ = _oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
        reihe = reihe_von(bericht)
        bemerkung = (angaben.bemerkung or "").strip() or None
        with _berichtsfehler():
            bericht_gib_frei(sitzungen, speicher, bericht_id, person.wer, bemerkung)
        return _berichte(reihe)

    @api.post("/pruefberichte/{bericht_id}/weitergaben", tags=["Prüfberichte"])
    def weitergabe_festhalten(
        person: Weitergebend, s: Lesend, bericht_id: int, angaben: m.WeitergabeEin
    ) -> m.Pruefberichte:
        """Hält fest, dass ein Kunde diese Fassung bekommen hat oder nicht braucht.

        Rolle: pruefen oder fachverantwortung. Verschickt wird hier nichts.
        """
        bericht, _ = _oder_404(abfragen.pruefbericht(s, bericht_id), "Den Prüfbericht")
        reihe = reihe_von(bericht)
        with _berichtsfehler():
            halte_fest(
                sitzungen,
                bericht_id,
                angaben.empfaenger,
                person.wer,
                art=angaben.art,
                am=angaben.am,
                bemerkung=angaben.bemerkung,
            )
        return _berichte(reihe)

    @api.get("/kunden", tags=["Prüfberichte"])
    def kunden(s: Lesend) -> list[str]:
        """Wer schon einmal einen Bericht bekommen hat, als Vorschlag beim Eintragen."""
        return bekannte_kunden(s)

    # --- Vergleiche ----------------------------------------------------------------------

    @api.get("/vergleich/pdf", tags=["Vergleiche"])
    def vergleich_pdf(
        person: Angemeldet,
        versuch_id: Annotated[list[int], Query(min_length=MINDESTENS, max_length=HOECHSTENS)],
    ) -> Response:
        """Mehrere Dauerläufe nebeneinander, der zuerst genannte ist der Bezug.

        Entsteht bei jedem Abruf neu und wird nicht abgelegt. Eine Freigabe gibt es nicht.
        """
        with _berichtsfehler():
            return _pdf(*erstelle_vergleich(sitzungen, versuch_id, wer=person.name))

    @api.get("/vergleiche", tags=["Vergleiche"])
    def vergleiche(s: Lesend) -> list[m.VergleichAus]:
        """Die als Bericht abgelegten Vergleiche, der jüngste zuerst."""
        return abfragen.vergleiche(s)

    @api.post("/vergleiche", tags=["Vergleiche"])
    def vergleich_ablegen(person: Pruefend, angaben: m.VergleichEin) -> m.VergleichAbgelegt:
        """Legt einen Vergleich als Bericht ab, als Entwurf. Rolle: pruefen.

        Zu jedem Lauf muss der heutige Prüfbericht freigegeben sein. Gibt es den Vergleich
        schon, bekommt er bei geänderten Daten eine neue Fassung statt einer neuen Nummer.
        """
        with _berichtsfehler():
            abgelegt = lege_vergleich_ab(sitzungen, speicher, angaben.versuch_ids, wer=person.wer)
        return m.VergleichAbgelegt(id=abgelegt.vergleich_id, neu=abgelegt.neu)

    @api.get("/vergleiche/{vergleich_id}", tags=["Vergleiche"])
    def vergleich(s: Lesend, vergleich_id: int) -> m.VergleichAus:
        return _oder_404(next(iter(abfragen.vergleiche(s, vergleich_id)), None), "Den Vergleich")

    @api.get("/vergleiche/{vergleich_id}/pruefberichte", tags=["Vergleiche"])
    def vergleichsberichte(vergleich_id: int) -> m.Pruefberichte:
        """Alle Fassungen des Vergleichsberichts, die jüngste zuerst."""
        return _berichte(Reihe("vergleich", vergleich_id))

    @api.post("/vergleiche/{vergleich_id}/pruefberichte", tags=["Vergleiche"])
    def vergleichsbericht_erstellen(person: Pruefend, vergleich_id: int) -> m.Pruefberichte:
        """Erstellt eine neue Fassung als Entwurf. Rolle: pruefen. Von selbst geschieht das nie."""
        with _berichtsfehler():
            fassung = erstelle_zum_vergleich(sitzungen, speicher, vergleich_id, wer=person.wer)
        _neu_oder_409(fassung.neu, fassung.nummer)
        return _berichte(Reihe("vergleich", vergleich_id))

    # --- Rechenvorschriften --------------------------------------------------------------

    @api.get("/rechenvorschriften", tags=["Rechenvorschriften"])
    def rechenvorschriften(s: Lesend) -> m.Rechenvorschriften:
        return abfragen.rechenvorschriften(s)

    @api.get("/rechenvorschriften/{version}/quelltext", tags=["Rechenvorschriften"])
    def quelltext(s: Lesend, version: str) -> m.Quelltext:
        """Wie eine Version rechnet: ihre Dateien und wo darin welcher Kennwert entsteht."""
        return _oder_404(abfragen.quelltext(s, version), f"Den Quelltext der Version {version}")

    @api.post("/rechenvorschriften/{version}/freigabe", tags=["Rechenvorschriften"])
    def freigabe(
        person: Fachlich, s: Lesend, version: str, angaben: m.Freigabe
    ) -> m.Rechenvorschriften:
        """Gibt eine Version frei. Rolle: fachverantwortung.

        Freigeben lässt sich nur eine Version, mit der schon gerechnet wurde.
        """
        bekannt = s.scalars(select(Vorschrift).where(Vorschrift.version == version)).one_or_none()
        _oder_404(bekannt, f"Die Version {version}")
        if not gib_frei(sitzungen, version, person.wer, bemerkung=angaben.bemerkung):
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Version {version} ist schon freigegeben"
            )
        s.expire_all()
        return abfragen.rechenvorschriften(s)

    # --- Regeln --------------------------------------------------------------------------

    @api.get("/regeln", tags=["Regeln"])
    def regeln(s: Lesend) -> m.Regeln:
        """Die Regeln, wie sie gelten, offene Vorschläge und was keiner Regel bekannt ist."""
        return abfragen.regelwerk(s)

    @api.get("/regeln/fassungen", tags=["Regeln"])
    def regel_fassungen(
        s: Lesend, messprogramm: str, pruefstand: str | None = None
    ) -> list[m.RegelFassung]:
        """Alle Fassungen einer Regel oder Ausnahme, die jüngste zuerst."""
        return abfragen.regel_fassungen(s, messprogramm, pruefstand)

    def _regel(regel_id: int) -> m.RegelFassung:
        with sitzungen() as s:
            regel = s.get(Regel, regel_id)
            return abfragen.regel_fassung(_oder_404(regel, f"Die Fassung {regel_id}"))

    @api.post("/regeln/vorschlaege", tags=["Regeln"])
    def regel_vorschlagen(person: Vorschlagend, angaben: m.VorschlagEin) -> m.RegelFassung:
        """Eine neue Fassung als Vorschlag. Rolle: pruefen oder fachverantwortung.

        Ohne Prüfstand eine Grundregel (grundregel), mit Prüfstand eine Ausnahme (ausnahme).
        Was so nicht gelten kann, lehnt die Schnittstelle mit allen Gründen ab.
        """
        inhalt = angaben.ausnahme if angaben.pruefstand else angaben.grundregel
        if inhalt is None:
            fehlt = "ausnahme" if angaben.pruefstand else "grundregel"
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Es fehlt «{fehlt}»")
        try:
            regel_id = schlage_vor(
                sitzungen,
                messprogramm=angaben.messprogramm.strip(),
                pruefstand=(angaben.pruefstand or "").strip() or None,
                inhalt=inhalt.model_dump(),
                wer=person.wer,
                bemerkung=angaben.bemerkung,
            )
        except Ungueltig as fehler:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(fehler)) from fehler
        return _regel(regel_id)

    @api.get("/regeln/vorschlaege/{regel_id}/vorschau", tags=["Regeln"])
    def regel_vorschau(s: Lesend, regel_id: int) -> m.Vorschau:
        """Die jüngsten betroffenen Dateien, gelesen mit der geltenden und der neuen Regel."""
        regel = _oder_404(s.get(Regel, regel_id), f"Die Fassung {regel_id}")
        v = regel_vorschau_lesen(sitzungen, regel_id)
        return m.Vorschau(
            regel=abfragen.regel_fassung(regel),
            dateien=[
                m.Gelesen(
                    datei_id=g.datei_id,
                    schluessel=g.schluessel,
                    pruefstand=g.pruefstand,
                    vorher=abfragen.lesart(g.vorher),
                    nachher=abfragen.lesart(g.nachher),
                    aendert=g.aendert,
                )
                for g in v.dateien
            ],
            ohne_aufbau=v.ohne_aufbau,
        )

    @api.post("/regeln/vorschlaege/{regel_id}/freigabe", tags=["Regeln"])
    def regel_freigeben(
        person: Fachlich, regel_id: int, angaben: m.RegelFreigabe
    ) -> m.RegelFreigegeben:
        """Der Vorschlag gilt ab jetzt, die betroffenen Dateien werden neu untersucht.

        Rolle: fachverantwortung.
        """
        _regel(regel_id)
        try:
            frei = regel_gib_frei(sitzungen, regel_id, person.wer, angaben.bemerkung)
        except LookupError as fehler:
            raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
        except Ungueltig as fehler:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(fehler)) from fehler
        return m.RegelFreigegeben(regel=_regel(regel_id), angestossen=len(frei.angestossen))

    @api.post("/regeln/vorschlaege/{regel_id}/verwerfen", tags=["Regeln"])
    def regel_verwerfen(person: Vorschlagend, regel_id: int) -> m.RegelFassung:
        """Ein offener Vorschlag gilt nie. Rolle: pruefen oder fachverantwortung."""
        _regel(regel_id)
        try:
            verwirf(sitzungen, regel_id)
        except LookupError as fehler:
            raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
        return _regel(regel_id)

    app.include_router(api)
    return app


def beschreibung(app: FastAPI) -> dict[str, Any]:
    """Die Beschreibung der Schnittstelle, aus der die Typen der Oberfläche entstehen."""
    return app.openapi()
