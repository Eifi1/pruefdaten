"""Schreibt Dimensionen und Fakten des Sternschemas.

Die Dimensionen werden aus dem Verzeichnis der Fachlogik und aus der Buchführung gefüllt
und ohne Historisierung geführt: Eine geänderte Eigenschaft wird überschrieben. Die Fakten
tragen Fassung und Version. Dieselbe Fassung mit derselben Version noch einmal zu
schreiben ersetzt die Zeilen. Eine andere Version kommt dazu, die alten Zeilen bleiben.
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Basis,
    Datei,
    DimKanal,
    DimKennwertart,
    DimKlasse,
    DimMessdatei,
    DimPruefstand,
    DimRegelkreis,
    DimVersuch,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    FaktRegelguete,
    Pruefstand,
    Rechenvorschrift,
    Versuch,
)
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.auswertung import Ergebnis
from pruefdaten_fachlogik.herkunft import fingerabdruck, quelltext, stellen
from pruefdaten_fachlogik.rechnungen import rechnungen
from pruefdaten_fachlogik.verzeichnis import (
    KANAELE,
    KENNWERTARTEN,
    KLASSIERUNGEN,
    NACH_SIGNAL,
    REGELKREISE,
)

FAKTEN: list[type[Basis]] = [
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKennwertDatei,
    FaktRegelguete,
    FaktKollektiv,
]

# Die Datumsdimension reicht so weit, wie die Migration sie gefüllt hat
ERSTES_JAHR, LETZTES_JAHR = 2020, 2039


@dataclass(frozen=True)
class Verzeichnis:
    """Die künstlichen Schlüssel zu den Namen aus dem Verzeichnis der Fachlogik."""

    kanal: dict[str, int]
    kennwertart: dict[str, int]
    regelkreis: dict[str, int]
    klasse: dict[str, list[int]]  # je Messgrösse die Schlüssel der Klassen in ihrer Reihenfolge


def _schreibe_ueber(
    sitzung: Session, tabelle: type[Basis], eindeutig: str, kuenstlich: str, /, **werte: Any
) -> int:
    """Legt die Zeile an oder überschreibt ihre Eigenschaften.

    eindeutig ist die Spalte, an der die Zeile erkannt wird. Zurück kommt der künstliche
    Schlüssel aus der Spalte kuenstlich. Erst lesen, dann schreiben: Ein Einfügen, das am
    vorhandenen Eintrag scheitert, würde jedes Mal eine Schlüsselnummer verbrauchen.
    """
    gesucht = select(tabelle).where(getattr(tabelle, eindeutig) == werte[eindeutig])
    zeile = sitzung.scalars(gesucht).one_or_none()
    if zeile is None:
        # Legt gleichzeitig jemand dieselbe Zeile an, gewinnt einer, und beide lesen sie
        sitzung.execute(insert(tabelle).values(**werte).on_conflict_do_nothing())
        zeile = sitzung.scalars(gesucht).one()
    for name, wert in werte.items():
        setattr(zeile, name, wert)
    sitzung.flush()
    return int(getattr(zeile, kuenstlich))


def trage_version_ein(sitzung: Session, version: str) -> None:
    """Eine neue Version ist bekannt, aber nicht freigegeben."""
    sitzung.execute(insert(Rechenvorschrift).values(version=version).on_conflict_do_nothing())
    if version == VERSION:
        sitzung.execute(
            update(Rechenvorschrift)
            .where(Rechenvorschrift.version == version, Rechenvorschrift.rechnungen.is_(None))
            .values(rechnungen=[asdict(r) for r in rechnungen()])
        )


class AndererQuelltext(RuntimeError):
    """Die installierte Fachlogik trägt die Version eines anderen Quelltexts."""


def lege_quelltext_ab(sitzung: Session) -> None:
    """Hält beim ersten Rechnen mit der installierten Version deren Quelltext fest.

    Liegt für sie schon ein anderer, rechnet die Plattform nicht: Sonst trügen Kennwerte
    eine Version, deren Quelltext nicht der ist, der sie gerechnet hat. Die Prüfdateien
    fangen das schon in der Pipeline ab, das hier ist die zweite Sicherung.
    """
    dateien = quelltext()
    vorschrift = sitzung.get(Rechenvorschrift, VERSION, with_for_update=True)
    assert vorschrift is not None, "trage_version_ein zuerst"
    if vorschrift.quelltext is None:
        vorschrift.quelltext = dateien
        vorschrift.stellen = [asdict(s) for s in stellen(dateien)]
        vorschrift.quelltext_am = datetime.now(UTC)
        sitzung.flush()
    elif fingerabdruck(vorschrift.quelltext) != fingerabdruck(dateien):
        raise AndererQuelltext(
            f"Die Fachlogik hat sich geändert, ihre Version {VERSION} nicht. Unter dieser "
            "Version liegt schon ein anderer Quelltext. Version in fachlogik/pyproject.toml "
            "erhöhen und die Prüfdateien neu bestätigen, dann neu verarbeiten."
        )


def _klassen(sitzung: Session) -> dict[str, list[int]]:
    schluessel: dict[str, list[int]] = {}
    for k in KLASSIERUNGEN:
        grenzen = k.grenzen
        gesucht = (
            select(DimKlasse.klasse_key, DimKlasse.untergrenze, DimKlasse.obergrenze)
            .where(DimKlasse.messgroesse == k.messgroesse, DimKlasse.grenzen_fassung == k.fassung)
            .order_by(DimKlasse.nummer)
        )
        zeilen = sitzung.execute(gesucht).all()
        if not zeilen:
            sitzung.execute(
                insert(DimKlasse)
                .values(
                    [
                        {
                            "messgroesse": k.messgroesse,
                            "grenzen_fassung": k.fassung,
                            "nummer": nummer,
                            "untergrenze": float(grenzen[nummer - 1]),
                            "obergrenze": float(grenzen[nummer]),
                            "einheit": k.einheit,
                        }
                        for nummer in range(1, len(grenzen))
                    ]
                )
                .on_conflict_do_nothing()
            )
            zeilen = sitzung.execute(gesucht).all()
        gespeichert = [zeilen[0].untergrenze, *(z.obergrenze for z in zeilen)]
        if len(gespeichert) != len(grenzen) or not np.allclose(gespeichert, grenzen):
            raise RuntimeError(
                f"Die Klassengrenzen für {k.messgroesse} wurden geändert, ohne die Fassung "
                f"{k.fassung} zu erhöhen. Kollektive wären nicht mehr addierbar."
            )
        schluessel[k.messgroesse] = [z.klasse_key for z in zeilen]
    return schluessel


def gleiche_verzeichnis_ab(sitzung: Session) -> Verzeichnis:
    """Bringt die Dimensionen auf den Stand des Verzeichnisses der Fachlogik."""
    return Verzeichnis(
        kanal={
            k.signal: _schreibe_ueber(
                sitzung,
                DimKanal,
                "signal",
                "kanal_key",
                signal=k.signal,
                messgroesse=k.messgroesse,
                einheit=k.einheit,
                rolle=k.rolle,
                art=k.art,
            )
            for k in KANAELE
        },
        kennwertart={
            a.name: _schreibe_ueber(
                sitzung,
                DimKennwertart,
                "name",
                "kennwertart_key",
                name=a.name,
                beschreibung=a.beschreibung,
                einheit=a.einheit,
            )
            for a in KENNWERTARTEN
        },
        regelkreis={
            r.name: _schreibe_ueber(
                sitzung,
                DimRegelkreis,
                "name",
                "regelkreis_key",
                name=r.name,
                soll_signal=r.soll_signal,
                ist_signal=r.ist_signal,
                einheit=r.einheit,
            )
            for r in REGELKREISE
        },
        klasse=_klassen(sitzung),
    )


def datum_key(zeit: datetime) -> int:
    if not ERSTES_JAHR <= zeit.year <= LETZTES_JAHR:
        raise ValueError(
            f"Die Startzeit {zeit:%d.%m.%Y} liegt ausserhalb von {ERSTES_JAHR} bis {LETZTES_JAHR}"
        )
    return zeit.year * 10000 + zeit.month * 100 + zeit.day


def schreibe(
    sitzung: Session, datei: Datei, versuch: Versuch, fassung: int, version: str, e: Ergebnis
) -> None:
    """Alle Kennwerte einer Fassung in der Transaktion des Aufrufers."""
    trage_version_ein(sitzung, version)
    if version == VERSION:
        lege_quelltext_ab(sitzung)
    verzeichnis = gleiche_verzeichnis_ab(sitzung)
    pruefstand = sitzung.get_one(Pruefstand, datei.pruefstand_id)
    gemeinsam = {
        "messdatei_key": _schreibe_ueber(
            sitzung,
            DimMessdatei,
            "buch_id",
            "messdatei_key",
            buch_id=datei.id,
            schluessel=datei.schluessel,
            lastzyklus=datei.lastzyklus,
            startzeit=datei.startzeit,
            gueltige_fassung=fassung,
        ),
        "fassung": fassung,
        "version": version,
        "pruefstand_key": _schreibe_ueber(
            sitzung,
            DimPruefstand,
            "buch_id",
            "pruefstand_key",
            buch_id=pruefstand.id,
            name=pruefstand.name,
            messprogramm=pruefstand.messprogramm,
        ),
        "versuch_key": _schreibe_ueber(
            sitzung,
            DimVersuch,
            "buch_id",
            "versuch_key",
            buch_id=versuch.id,
            name=versuch.name,
            auftrag=versuch.auftrag,
            projekt=versuch.projekt,
            pruefling=versuch.pruefling,
        ),
        "datum_key": datum_key(datei.startzeit or datei.eingegangen_am),
    }

    for tabelle in FAKTEN:
        sitzung.execute(
            delete(tabelle).where(
                tabelle.__table__.c.messdatei_key == gemeinsam["messdatei_key"],
                tabelle.__table__.c.fassung == fassung,
                tabelle.__table__.c.version == version,
            )
        )

    zeilen: dict[type[Basis], list[dict[str, Any]]] = {
        FaktKennwertKanal: [
            {
                **gemeinsam,
                "kanal_key": verzeichnis.kanal[signal],
                "minimum": g.minimum,
                "maximum": g.maximum,
                "mittelwert": g.mittelwert,
                "anzahl_werte": g.anzahl_werte,
            }
            for signal, g in e.grund.items()
        ],
        FaktKennwertZusatz: [
            {
                **gemeinsam,
                "kanal_key": verzeichnis.kanal[signal],
                "kennwertart_key": verzeichnis.kennwertart[art],
                "wert": wert,
            }
            for (signal, art), wert in e.zusatz.items()
        ],
        FaktKennwertDatei: [
            {
                **gemeinsam,
                "dauer_s": e.datei.dauer_s,
                "abtastrate_hz": e.datei.abtastrate_hz,
                "anzahl_schwingspiele": e.datei.anzahl_schwingspiele,
                "steifigkeit_n_je_mm": e.datei.steifigkeit_n_je_mm,
                "arbeit_j": e.datei.arbeit_j,
            }
        ],
        FaktRegelguete: [
            {
                **gemeinsam,
                "regelkreis_key": verzeichnis.regelkreis[kreis],
                "mae": r.mae,
                "rmse": r.rmse,
                "groesste_abweichung": r.groesste_abweichung,
                "r2": r.r2,
                "anzahl_werte": r.anzahl_werte,
            }
            for kreis, r in e.regelguete.items()
        ],
        FaktKollektiv: [
            {
                **gemeinsam,
                "kanal_key": verzeichnis.kanal[signal],
                "klasse_von_key": klassen[von],
                "klasse_nach_key": klassen[nach],
                "anzahl_schwingspiele": int(kollektiv.anzahl[von, nach]),
            }
            for signal, kollektiv in e.kollektiv.items()
            for klassen in [verzeichnis.klasse[NACH_SIGNAL[signal].messgroesse]]
            for von, nach in np.argwhere(kollektiv.anzahl > 0).tolist()
        ],
    }
    for tabelle, inhalt in zeilen.items():
        if inhalt:
            sitzung.execute(insert(tabelle), inhalt)
