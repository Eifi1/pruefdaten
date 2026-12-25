"""Was die Übergabedienste im Speicher hinterlassen, und wie ihre Dauerläufe stehen."""

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Fassung, Pruefstand
from pruefdaten_plattform import LEBENSZEICHEN, MELDUNGEN, schluessel_entscheid
from pruefdaten_plattform.speicher import Speicher
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.gemeinsam import hoechste_fassung
from pruefdaten_schnittstelle.profillauf import GRENZEN, profillaeufe


def _zeit(wert: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(wert)
    except TypeError, ValueError:
        return None


def messrechner(sitzung: Session, speicher: Speicher) -> list[m.Messrechner]:
    """Je Prüfstand das letzte Lebenszeichen des Übergabedienstes."""
    zeichen: dict[str, dict[str, Any]] = {}
    for schluessel in speicher.schluessel(f"{LEBENSZEICHEN}/"):
        roh = speicher.lies(schluessel)
        if roh is not None:
            inhalt = json.loads(roh)
            zeichen[str(inhalt.get("pruefstand"))] = inhalt
    bekannt = set(sitzung.scalars(select(Pruefstand.name))) - {"unbekannt"}
    # .all(): dict() nähme das Ergebnis sonst als Zuordnung und scheiterte
    geloescht: dict[str, int] = dict(
        sitzung.execute(
            select(Pruefstand.name, func.count())
            .select_from(Fassung)
            .join(Datei, Datei.id == Fassung.datei_id)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .where(Fassung.lokal_geloescht_am.is_not(None), Fassung.nummer == hoechste_fassung)
            .group_by(Pruefstand.name)
        ).all()
    )
    return [
        m.Messrechner(
            pruefstand=name,
            letzter_kontakt=_zeit(zeichen.get(name, {}).get("zeit")),
            laufend=[m.Laufend.model_validate(x) for x in zeichen.get(name, {}).get("laufend", [])],
            wartet_auf_hochladen=zeichen.get(name, {}).get("wartet_auf_hochladen"),
            wartend=[m.Wartend.model_validate(w) for w in zeichen.get(name, {}).get("wartend", [])],
            wartet_auf_quittung=zeichen.get(name, {}).get("wartet_auf_quittung"),
            lokal_vorhanden=zeichen.get(name, {}).get("lokal_vorhanden"),
            freier_platz_byte=zeichen.get(name, {}).get("freier_platz_byte"),
            aufbewahrung_tage=zeichen.get(name, {}).get("aufbewahrung_tage"),
            lokal_geloescht=geloescht.get(name, 0),
        )
        for name in sorted(bekannt | zeichen.keys())
    ]


def liegen_geblieben(speicher: Speicher) -> list[m.LiegenGeblieben]:
    """Vorläufige Dateien, die ein Übergabedienst als liegen geblieben gemeldet hat."""
    meldungen = []
    for schluessel in sorted(speicher.schluessel(f"{MELDUNGEN}/")):
        roh = speicher.lies(schluessel)
        if roh is None:
            continue
        inhalt = json.loads(roh)
        if inhalt.get("art") != "liegen_geblieben" or inhalt.get("erledigt"):
            continue
        entscheid = speicher.lies(schluessel_entscheid(inhalt["pruefstand"], inhalt["datei"]))
        if entscheid is not None:
            gewaehlt = json.loads(entscheid)
            inhalt |= {
                "entscheid": gewaehlt.get("entscheid"),
                "entschieden_von": gewaehlt.get("wer"),
                "entschieden_am": gewaehlt.get("zeit"),
            }
        meldungen.append(m.LiegenGeblieben.model_validate(inhalt))
    return meldungen


def alle_profillaeufe(sitzung: Session, speicher: Speicher) -> m.Profillaeufe:
    return m.Profillaeufe(
        grenzen=GRENZEN,
        laeufe=profillaeufe(sitzung, messrechner(sitzung, speicher), datetime.now(UTC)),
    )
