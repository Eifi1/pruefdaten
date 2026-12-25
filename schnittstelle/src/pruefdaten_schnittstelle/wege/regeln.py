"""Regeln der Klassifizierung: ansehen, vorschlagen, freigeben."""

from fastapi import APIRouter, HTTPException, status

from pruefdaten_datenbank.modelle import Regel
from pruefdaten_plattform.regelpflege import Ungueltig, schlage_vor, verwirf
from pruefdaten_plattform.regelpflege import gib_frei as regel_gib_frei
from pruefdaten_plattform.regelpflege import vorschau as regel_vorschau_lesen
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen import regeln as abfragen
from pruefdaten_schnittstelle.abhaengigkeiten import (
    Fachlich,
    Lesend,
    Umgebung,
    Vorschlagend,
    oder_404,
)

wege = APIRouter()


@wege.get("/regeln", tags=["Regeln"])
def regeln(s: Lesend) -> m.Regeln:
    """Die Regeln, wie sie gelten, offene Vorschläge und was keiner Regel bekannt ist."""
    return abfragen.regelwerk(s)


@wege.get("/regeln/fassungen", tags=["Regeln"])
def regel_fassungen(
    s: Lesend, messprogramm: str, pruefstand: str | None = None
) -> list[m.RegelFassung]:
    """Alle Fassungen einer Regel oder Ausnahme, die jüngste zuerst."""
    return abfragen.regel_fassungen(s, messprogramm, pruefstand)


def _regel(umgebung: Umgebung, regel_id: int) -> m.RegelFassung:
    with umgebung.sitzungen() as s:
        regel = s.get(Regel, regel_id)
        return abfragen.regel_fassung(oder_404(regel, f"Die Fassung {regel_id}"))


@wege.post("/regeln/vorschlaege", tags=["Regeln"])
def regel_vorschlagen(
    umgebung: Umgebung, person: Vorschlagend, angaben: m.VorschlagEin
) -> m.RegelFassung:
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
            umgebung.sitzungen,
            messprogramm=angaben.messprogramm.strip(),
            pruefstand=(angaben.pruefstand or "").strip() or None,
            inhalt=inhalt.model_dump(),
            wer=person.wer,
            bemerkung=angaben.bemerkung,
        )
    except Ungueltig as fehler:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(fehler)) from fehler
    return _regel(umgebung, regel_id)


@wege.get("/regeln/vorschlaege/{regel_id}/vorschau", tags=["Regeln"])
def regel_vorschau(umgebung: Umgebung, s: Lesend, regel_id: int) -> m.Vorschau:
    """Die jüngsten betroffenen Dateien, gelesen mit der geltenden und der neuen Regel."""
    regel = oder_404(s.get(Regel, regel_id), f"Die Fassung {regel_id}")
    v = regel_vorschau_lesen(umgebung.sitzungen, regel_id)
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


@wege.post("/regeln/vorschlaege/{regel_id}/freigabe", tags=["Regeln"])
def regel_freigeben(
    umgebung: Umgebung, person: Fachlich, regel_id: int, angaben: m.RegelFreigabe
) -> m.RegelFreigegeben:
    """Der Vorschlag gilt ab jetzt, die betroffenen Dateien werden neu untersucht.

    Rolle: fachverantwortung.
    """
    _regel(umgebung, regel_id)
    try:
        frei = regel_gib_frei(umgebung.sitzungen, regel_id, person.wer, angaben.bemerkung)
    except LookupError as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    except Ungueltig as fehler:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(fehler)) from fehler
    return m.RegelFreigegeben(regel=_regel(umgebung, regel_id), angestossen=len(frei.angestossen))


@wege.post("/regeln/vorschlaege/{regel_id}/verwerfen", tags=["Regeln"])
def regel_verwerfen(umgebung: Umgebung, person: Vorschlagend, regel_id: int) -> m.RegelFassung:
    """Ein offener Vorschlag gilt nie. Rolle: pruefen oder fachverantwortung."""
    _regel(umgebung, regel_id)
    try:
        verwirf(umgebung.sitzungen, regel_id)
    except LookupError as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    return _regel(umgebung, regel_id)
