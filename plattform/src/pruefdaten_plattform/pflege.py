"""Pflege eines Versuchs aus der Oberfläche: Stammdaten berichtigen, Grenzen setzen.

Jede Änderung steht mit Zeit, Person, altem und neuem Wert in buch.versuch_aenderung. Die
Dimension des Versuchs in den Kennwerten folgt sofort: Die Sichten des Labors zeigen die
berichtigten Angaben, ohne dass eine Datei neu gerechnet wird.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import DimVersuch, Grenze, Versuch, VersuchAenderung
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.handelnd import Wer, kennung_von, name_von

# Was sich am Versuch berichtigen lässt. Der Name kommt aus dem Dateikopf und bleibt.
STAMMDATEN = ("auftrag", "projekt", "pruefling", "lastzyklen_geplant")
_IN_DER_DIMENSION = ("auftrag", "projekt", "pruefling")


@dataclass(frozen=True)
class Aenderung:
    feld: str
    alt: str | None
    neu: str | None


@dataclass(frozen=True)
class GrenzWerte:
    r2_mindestens: float
    abweichung_hoechstens: float


def _text(wert: object) -> str | None:
    return None if wert is None else str(wert)


def _merke(sitzung: Session, versuch_id: int, wer: Wer, a: Aenderung, jetzt: datetime) -> None:
    sitzung.add(
        VersuchAenderung(
            versuch_id=versuch_id,
            zeit=jetzt,
            wer=name_von(wer),
            wer_kennung=kennung_von(wer),
            feld=a.feld,
            alt=a.alt,
            neu=a.neu,
        )
    )


def pflege_versuch(
    sitzungen: Sitzungen,
    versuch_id: int,
    wer: Wer,
    werte: dict[str, str | int | None],
    *,
    jetzt: datetime | None = None,
) -> list[Aenderung]:
    """Setzt die genannten Stammdaten. Gibt zurück, was sich wirklich geändert hat.

    LookupError, wenn es den Versuch nicht gibt; ValueError bei einem unbekannten Feld.
    """
    unbekannt = set(werte) - set(STAMMDATEN)
    if unbekannt:
        raise ValueError(f"Nicht zu berichtigen: {', '.join(sorted(unbekannt))}")
    jetzt = jetzt or datetime.now(UTC)
    with sitzungen.begin() as sitzung:
        versuch = sitzung.scalars(
            select(Versuch).where(Versuch.id == versuch_id).with_for_update()
        ).one_or_none()
        if versuch is None:
            raise LookupError(f"Den Versuch {versuch_id} gibt es nicht")
        aenderungen = []
        for feld, neu in werte.items():
            alt = getattr(versuch, feld)
            if alt == neu:
                continue
            setattr(versuch, feld, neu)
            aenderung = Aenderung(feld, _text(alt), _text(neu))
            _merke(sitzung, versuch_id, wer, aenderung, jetzt)
            aenderungen.append(aenderung)
        fuer_dimension = {f: werte[f] for f in _IN_DER_DIMENSION if f in werte}
        if fuer_dimension:
            sitzung.execute(
                update(DimVersuch).where(DimVersuch.buch_id == versuch_id).values(**fuer_dimension)
            )
    return aenderungen


def setze_grenze(
    sitzungen: Sitzungen,
    versuch_id: int,
    regelkreis: str,
    wer: Wer,
    werte: GrenzWerte | None,
    *,
    jetzt: datetime | None = None,
) -> list[Aenderung]:
    """Setzt die eigene Grenze eines Regelkreises für den Versuch. None: wieder die übliche."""
    jetzt = jetzt or datetime.now(UTC)
    with sitzungen.begin() as sitzung:
        if sitzung.get(Versuch, versuch_id) is None:
            raise LookupError(f"Den Versuch {versuch_id} gibt es nicht")
        bisher = sitzung.get(Grenze, (versuch_id, regelkreis), with_for_update=True)
        alt = GrenzWerte(bisher.r2_mindestens, bisher.abweichung_hoechstens) if bisher else None
        if alt == werte:
            return []
        if werte is None:
            assert bisher is not None
            sitzung.delete(bisher)
        elif bisher is None:
            sitzung.add(
                Grenze(
                    versuch_id=versuch_id,
                    regelkreis=regelkreis,
                    r2_mindestens=werte.r2_mindestens,
                    abweichung_hoechstens=werte.abweichung_hoechstens,
                )
            )
        else:
            bisher.r2_mindestens = werte.r2_mindestens
            bisher.abweichung_hoechstens = werte.abweichung_hoechstens
        aenderungen = []
        for name, feld in (
            ("R² mindestens", "r2_mindestens"),
            ("Abweichung höchstens", "abweichung_hoechstens"),
        ):
            vorher = _text(getattr(alt, feld)) if alt else "üblich"
            nachher = _text(getattr(werte, feld)) if werte else "üblich"
            if vorher != nachher:
                aenderung = Aenderung(f"Grenze {regelkreis}: {name}", vorher, nachher)
                _merke(sitzung, versuch_id, wer, aenderung, jetzt)
                aenderungen.append(aenderung)
    return aenderungen
