"""Was unter der Kennung einer Person festgehalten ist.

Jede Tabelle, die eine Kennung führt, ist eine Quelle in QUELLEN. Kommt eine dazu, kommt hier
eine Zeile dazu.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    Ereignis,
    FeRechnung,
    Pruefbericht,
    Regel,
    Vergleich,
    Versuch,
    VersuchAenderung,
    Weitergabe,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform import dateiname
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_schnittstelle import modelle as m

HANDLUNGEN = 50

type Spalte = InstrumentedAttribute[Any]


@dataclass(frozen=True)
class Quelle:
    """Wo eine Art von Handlung steht, und wie sie sich liest."""

    kennung: Spalte
    zeit: Spalte
    name: Spalte
    dazu: Select[*tuple[Any, ...]]  # was text und verweis brauchen, mit den Verknüpfungen
    text: Callable[[Any], str]
    verweis: Callable[[Any], str]
    rolle: Spalte | None = None

    def lies(self, sitzung: Session, kennung: str) -> list[m.Handlung]:
        spalten = [self.zeit.label("zeit"), self.name.label("name")]
        if self.rolle is not None:
            spalten.append(self.rolle.label("rolle"))
        return [
            m.Handlung(
                zeit=z.zeit,
                was=self.text(z),
                verweis=self.verweis(z),
                name=z.name,
                rolle=z.rolle if self.rolle is not None else None,
            )
            for z in sitzung.execute(
                self.dazu.add_columns(*spalten)
                .where(self.kennung == kennung)
                .order_by(self.zeit.desc())
                .limit(HANDLUNGEN)
            )
        ]


def _regel(z: Any) -> str:
    an = f" an {z.pruefstand}" if z.pruefstand else ""
    return f"Regel {z.messprogramm}{an}, Fassung {z.fassung}"


def _bericht(z: Any) -> str:
    return f"{z.versuch or kennung_des_vergleichs(z.vergleich)}: Bericht, Fassung {z.nummer}"


def _zum_bericht(z: Any) -> str:
    return f"/versuche/{z.versuch_id}" if z.versuch_id else f"/vergleiche/{z.vergleich_id}"


_REGEL = select(Regel.messprogramm, Regel.pruefstand, Regel.fassung)
_BERICHT = (
    select(
        Pruefbericht.nummer,
        Pruefbericht.versuch_id,
        Pruefbericht.vergleich_id,
        Versuch.name.label("versuch"),
        Vergleich.nummer.label("vergleich"),
    )
    .select_from(Pruefbericht)
    .outerjoin(Versuch, Versuch.id == Pruefbericht.versuch_id)
    .outerjoin(Vergleich, Vergleich.id == Pruefbericht.vergleich_id)
)

QUELLEN = (
    Quelle(
        VersuchAenderung.wer_kennung,
        VersuchAenderung.zeit,
        VersuchAenderung.wer,
        select(
            VersuchAenderung.feld, VersuchAenderung.versuch_id, Versuch.name.label("versuch")
        ).join(Versuch, Versuch.id == VersuchAenderung.versuch_id),
        lambda z: f"{z.versuch}: {z.feld} geändert",
        lambda z: f"/versuche/{z.versuch_id}",
    ),
    Quelle(
        Ereignis.wer_kennung,
        Ereignis.zeit,
        Ereignis.wer,
        select(Ereignis.grund, Ereignis.datei_id, Datei.schluessel).join(
            Datei, Datei.id == Ereignis.datei_id
        ),
        lambda z: f"{dateiname(z.schluessel)}: {z.grund}",
        lambda z: f"/dateien/{z.datei_id}",
    ),
    Quelle(
        Abgleichslauf.wer_kennung,
        Abgleichslauf.zeit,
        Abgleichslauf.wer,
        select(Abgleichslauf.id),
        lambda _: "Abgleich ausgelöst",
        lambda _: "/",
    ),
    Quelle(
        Regel.vorgeschlagen_kennung,
        Regel.vorgeschlagen_am,
        Regel.vorgeschlagen_von,
        _REGEL,
        lambda z: f"{_regel(z)} vorgeschlagen",
        lambda _: "/regeln",
    ),
    Quelle(
        Regel.freigegeben_kennung,
        Regel.freigegeben_am,
        Regel.freigegeben_von,
        _REGEL,
        lambda z: f"{_regel(z)} freigegeben",
        lambda _: "/regeln",
        rolle=Regel.freigegeben_rolle,
    ),
    Quelle(
        Vergleich.angelegt_kennung,
        Vergleich.angelegt_am,
        Vergleich.angelegt_von,
        select(Vergleich.id, Vergleich.nummer),
        lambda z: f"{kennung_des_vergleichs(z.nummer)} angelegt",
        lambda z: f"/vergleiche/{z.id}",
    ),
    Quelle(
        Pruefbericht.erstellt_kennung,
        Pruefbericht.erstellt_am,
        Pruefbericht.erstellt_von,
        _BERICHT,
        lambda z: f"{_bericht(z)} erstellt",
        _zum_bericht,
    ),
    Quelle(
        Pruefbericht.freigegeben_kennung,
        Pruefbericht.freigegeben_am,
        Pruefbericht.freigegeben_von,
        _BERICHT,
        lambda z: f"{_bericht(z)} freigegeben",
        _zum_bericht,
        rolle=Pruefbericht.freigegeben_rolle,
    ),
    Quelle(
        Weitergabe.erfasst_kennung,
        Weitergabe.erfasst_am,
        Weitergabe.erfasst_von,
        _BERICHT.add_columns(Weitergabe.empfaenger).join(
            Weitergabe, Weitergabe.pruefbericht_id == Pruefbericht.id
        ),
        lambda z: f"{_bericht(z)}: Weitergabe an {z.empfaenger} eingetragen",
        _zum_bericht,
    ),
    Quelle(
        Vorschrift.freigegeben_kennung,
        Vorschrift.freigegeben_am,
        Vorschrift.freigegeben_von,
        select(Vorschrift.version),
        lambda z: f"Rechenvorschrift {z.version} freigegeben",
        lambda _: "/rechenvorschriften",
        rolle=Vorschrift.freigegeben_rolle,
    ),
    Quelle(
        FeRechnung.angelegt_kennung,
        FeRechnung.angelegt_am,
        FeRechnung.angelegt_von,
        select(FeRechnung.id, FeRechnung.name.label("rechnung")),
        lambda z: f"FE-Rechnung {z.rechnung} gestartet",
        lambda z: f"/fe-rechnungen/{z.id}",
    ),
    Quelle(
        FeRechnung.abbruch_kennung,
        FeRechnung.abbruch_am,
        FeRechnung.abbruch_von,
        select(FeRechnung.id, FeRechnung.name.label("rechnung")),
        lambda z: f"FE-Rechnung {z.rechnung} abgebrochen",
        lambda z: f"/fe-rechnungen/{z.id}",
    ),
)


def handlungen(sitzung: Session, kennung: str) -> list[m.Handlung]:
    """Was unter einer Kennung festgehalten ist, über alle Tabellen, das Jüngste zuerst."""
    gefunden = [h for quelle in QUELLEN for h in quelle.lies(sitzung, kennung)]
    return sorted(gefunden, key=lambda h: h.zeit, reverse=True)[:HANDLUNGEN]
