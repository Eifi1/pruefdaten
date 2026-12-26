"""Was die Übergabedienste im Speicher hinterlassen: Lebenszeichen und liegen Gebliebenes.

Jedes Objekt kommt von einem anderen Rechner. Eines, das sich nicht lesen lässt, darf die
übrigen nicht verdecken: Der Messrechner erscheint dann als unlesbar, alles andere stimmt.
"""

import json
import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Fassung, Pruefstand
from pruefdaten_plattform import (
    ENTSCHEIDE,
    LEBENSZEICHEN,
    MELDUNGEN,
    PRUEFSTAND_UNBEKANNT,
    dateiname,
    schluessel_entscheid,
)
from pruefdaten_plattform.handelnd import Handelnd
from pruefdaten_plattform.speicher import Speicher

log = logging.getLogger(__name__)

type Entscheidung = Literal["uebergeben", "verwerfen"]


class Wartend(BaseModel):
    """Eine fertige Datei, die der Übergabedienst nicht hochladen konnte."""

    datei: str
    fertig_seit: AwareDatetime
    groesse_byte: int
    fehler: str


class LaufendeRegelguete(BaseModel):
    """Die Regelgüte über alles bisher Geschriebene, vom Übergabedienst mitgelesen."""

    regelkreis: str
    r2: float | None
    abweichung_anteil: float | None
    werte: int


class Laufend(BaseModel):
    """Eine vorläufige Datei, die das Messprogramm gerade schreibt."""

    datei: str
    groesse_byte: int
    geaendert: AwareDatetime
    regelguete: list[LaufendeRegelguete] = []  # leer ohne Vorgabe der Plattform


class Lebenszeichen(BaseModel):
    """Was ein Durchlauf des Übergabedienstes hinterlässt."""

    zeit: AwareDatetime
    laufend: list[Laufend] = []
    wartet_auf_hochladen: int | None = None
    wartend: list[Wartend] = []
    wartet_auf_quittung: int | None = None
    lokal_vorhanden: int | None = None
    freier_platz_byte: int | None = None
    aufbewahrung_tage: float | None = None


class Messrechner(BaseModel):
    pruefstand: str
    # Aus dem jüngsten Lebenszeichen, leer ohne eines
    letzter_kontakt: datetime | None
    laufend: list[Laufend]
    wartet_auf_hochladen: int | None
    wartend: list[Wartend]  # die ältesten, höchstens 20
    wartet_auf_quittung: int | None
    lokal_vorhanden: int | None  # übergeben und noch auf dem Messrechner
    freier_platz_byte: int | None
    aufbewahrung_tage: float | None
    # Aus der Buchführung: gültige Fassungen, die der Messrechner gelöscht hat
    lokal_geloescht: int
    unlesbar: bool  # es gibt ein Lebenszeichen, aber es lässt sich nicht lesen


class LiegenGeblieben(BaseModel):
    """Eine vorläufige Datei, die ein Übergabedienst als liegen geblieben gemeldet hat."""

    pruefstand: str
    datei: str
    groesse_byte: int
    letzte_aenderung: AwareDatetime  # gehört zum Entscheid: Er gilt nur für diesen Stand
    gemeldet_am: AwareDatetime
    # Der Entscheid des Labors, solange der Messrechner ihn noch nicht ausgeführt hat
    entscheid: Entscheidung | None = None
    entschieden_von: str | None = None
    entschieden_am: datetime | None = None


class _Entschieden(BaseModel):
    """Der Entscheid, wie er im Speicher liegt. Frühere nannten den Stand der Datei nicht."""

    entscheid: Entscheidung
    wer: str | None = None
    zeit: datetime | None = None
    letzte_aenderung: datetime | None = None


def _lies[T: BaseModel](form: type[T], schluessel: str, roh: bytes) -> T | None:
    try:
        return form.model_validate_json(roh)
    except ValidationError as fehler:
        log.warning("%s lässt sich nicht lesen: %s", schluessel, fehler)
        return None


def lies_lebenszeichen(objekte: Mapping[str, bytes]) -> dict[str, Lebenszeichen | None]:
    """Je Prüfstand sein Lebenszeichen, None, wenn es sich nicht lesen lässt."""
    return {
        dateiname(schluessel).removesuffix(".json"): _lies(Lebenszeichen, schluessel, roh)
        for schluessel, roh in objekte.items()
    }


def lies_liegen_gebliebene(
    meldungen: Mapping[str, bytes], entscheide: Mapping[str, bytes]
) -> list[LiegenGeblieben]:
    """Die offenen Meldungen, jede mit dem Entscheid, der genau diesen Stand der Datei meint."""
    offen = []
    for schluessel, roh in sorted(meldungen.items()):
        try:
            inhalt: Any = json.loads(roh)
        except ValueError:
            inhalt = None
        if not isinstance(inhalt, dict):
            log.warning("%s lässt sich nicht lesen", schluessel)
            continue
        if inhalt.get("art") != "liegen_geblieben" or inhalt.get("erledigt"):
            continue
        meldung = _lies(LiegenGeblieben, schluessel, roh)
        if meldung is None:
            continue
        ziel = schluessel_entscheid(meldung.pruefstand, meldung.datei)
        gewaehlt = _lies(_Entschieden, ziel, entscheide[ziel]) if ziel in entscheide else None
        if gewaehlt is not None and gewaehlt.letzte_aenderung == meldung.letzte_aenderung:
            meldung.entscheid = gewaehlt.entscheid
            meldung.entschieden_von = gewaehlt.wer
            meldung.entschieden_am = gewaehlt.zeit
        offen.append(meldung)
    return offen


def messrechner(sitzung: Session, speicher: Speicher) -> list[Messrechner]:
    """Je Prüfstand das letzte Lebenszeichen des Übergabedienstes."""
    zeichen = lies_lebenszeichen(speicher.inhalte(f"{LEBENSZEICHEN}/"))
    bekannt = set(sitzung.scalars(select(Pruefstand.name))) - {PRUEFSTAND_UNBEKANNT}
    juengste = (
        select(func.max(Fassung.nummer))
        .where(Fassung.datei_id == Datei.id)
        .correlate(Datei)
        .scalar_subquery()
    )
    geloescht = {
        z[0]: z[1]
        for z in sitzung.execute(
            select(Pruefstand.name, func.count())
            .select_from(Fassung)
            .join(Datei, Datei.id == Fassung.datei_id)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .where(Fassung.lokal_geloescht_am.is_not(None), Fassung.nummer == juengste)
            .group_by(Pruefstand.name)
        )
    }
    return [
        _messrechner(name, zeichen.get(name), geloescht.get(name, 0), unlesbar=name in zeichen)
        for name in sorted(bekannt | zeichen.keys())
    ]


def _messrechner(
    name: str, z: Lebenszeichen | None, geloescht: int, *, unlesbar: bool
) -> Messrechner:
    return Messrechner(
        pruefstand=name,
        letzter_kontakt=z.zeit if z else None,
        laufend=z.laufend if z else [],
        wartet_auf_hochladen=z.wartet_auf_hochladen if z else None,
        wartend=z.wartend if z else [],
        wartet_auf_quittung=z.wartet_auf_quittung if z else None,
        lokal_vorhanden=z.lokal_vorhanden if z else None,
        freier_platz_byte=z.freier_platz_byte if z else None,
        aufbewahrung_tage=z.aufbewahrung_tage if z else None,
        lokal_geloescht=geloescht,
        unlesbar=unlesbar and z is None,
    )


def liegen_geblieben(speicher: Speicher) -> list[LiegenGeblieben]:
    return lies_liegen_gebliebene(
        speicher.inhalte(f"{MELDUNGEN}/"), speicher.inhalte(f"{ENTSCHEIDE}/")
    )


def entscheide(
    speicher: Speicher,
    meldung: LiegenGeblieben,
    entscheid: Entscheidung,
    wer: Handelnd,
    am: datetime,
) -> None:
    """Legt den Entscheid ab. Der Übergabedienst führt ihn bei seinem nächsten Durchlauf aus,
    wenn die Datei dann noch dieselbe ist."""
    speicher.schreibe(
        schluessel_entscheid(meldung.pruefstand, meldung.datei),
        json.dumps(
            {
                "entscheid": entscheid,
                "wer": wer.name,
                "kennung": wer.kennung,
                "zeit": am.isoformat(),
                "letzte_aenderung": meldung.letzte_aenderung.isoformat(),
            }
        ).encode(),
    )
