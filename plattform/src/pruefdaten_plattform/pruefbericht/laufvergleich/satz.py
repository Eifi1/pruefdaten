"""Setzt den Vergleich als PDF, auf Abruf oder als Fassung des Berichts."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, ClassVar

from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.pruefbericht.anhang import Tabelle, als_csv
from pruefdaten_plattform.pruefbericht.daten import bereiche
from pruefdaten_plattform.pruefbericht.laufvergleich.laeufe import (
    Lauf,
    pruefe_auswahl,
    sammle_laeufe,
    versionen,
)
from pruefdaten_plattform.pruefbericht.laufvergleich.tabellen import hinweise, kennwerte, kopfdaten
from pruefdaten_plattform.pruefbericht.laufvergleich.zeichnung import diagramme
from pruefdaten_plattform.pruefbericht.setzen import (
    achse_der_lastzyklen,
    als_pdf,
    fuelle,
    gekuerzt,
)

VORLAGE = "2"  # der Vorlage vergleichsbericht.tex.j2, bei sichtbaren Änderungen erhöhen


@dataclass(frozen=True)
class Vergleichsangaben:
    """Ohne kennung ist es die Auswertung auf Abruf, mit kennung eine Fassung des Berichts."""

    vorlage: ClassVar[str] = "angaben-vergleich.tex.j2"

    laeufe: tuple[str, ...]  # nur für den Titel der Auswertung auf Abruf
    erstellt_am: datetime
    erstellt_von: str
    kennung: str | None = None
    nummer: int | None = None
    freigegeben_am: datetime | None = None
    freigegeben_von: str | None = None
    bemerkung: str | None = None

    @property
    def titel(self) -> str:
        if self.kennung is None:
            return f"Vergleich {', '.join(self.laeufe)}"
        entwurf = "" if self.freigegeben_am else " (Entwurf)"
        return f"Vergleichsbericht {self.kennung}, Fassung {self.nummer}{entwurf}"

    @property
    def wer(self) -> str:
        return self.freigegeben_von or self.erstellt_von

    @property
    def stand(self) -> datetime:
        return self.freigegeben_am or self.erstellt_am


def anhang(laeufe: Sequence[Lauf]) -> list[Tabelle]:
    """Dieselben Tabellen wie im Prüfbericht, alle Läufe untereinander."""
    return [
        replace(
            erste,
            kopf=("Versuch", *erste.kopf),
            zeilen=[
                (lauf.name, *zeile)
                for lauf in laeufe
                for tabelle in lauf.daten.tabellen
                if tabelle.datei == erste.datei
                for zeile in tabelle.zeilen
            ],
        )
        for erste in laeufe[0].daten.tabellen
    ]


def als_tex(
    laeufe: Sequence[Lauf],
    beigelegt: Sequence[Tabelle],
    aenderungen: dict[str, Any] | None = None,
) -> str:
    """Der Vergleich als TeX. Kennung, Fassung und Freigabe stehen in angaben.tex.

    aenderungen gibt es nur in einer Fassung (seit_der_letzten).
    """
    nummern = [n for lauf in laeufe for v in lauf.daten.verlaeufe for n, _ in v.punkte]
    nummern += [n for lauf in laeufe for r in lauf.daten.regelguete for n, _ in r.r2]
    d: dict[str, Any] = {
        "laeufe": [lauf.name for lauf in laeufe],
        "kopfdaten": kopfdaten(laeufe),
        "hinweise": hinweise(laeufe),
        "kennwerte": kennwerte(laeufe),
        "diagramme": diagramme(laeufe),
        "herkunft": [
            {
                "name": lauf.name,
                "vorschriften": versionen(lauf),
                "messdateien": sum(v.messdateien for v in lauf.daten.vorschriften),
                "nachgeliefert": gekuerzt(
                    bereiche(sorted({n for n, _ in lauf.daten.nachgeliefert}))
                ),
                "grundlage": lauf.daten.grundlage,
            }
            for lauf in laeufe
        ],
        "achse": achse_der_lastzyklen(nummern),
        "aenderungen": aenderungen,
    }
    return fuelle(
        "vergleichsbericht.tex.j2",
        d=d,
        anhang=[(t.datei, t.inhalt) for t in beigelegt],
        vorlage=VORLAGE,
    )


def erstelle_vergleich(
    sitzungen: Sitzungen,
    versuch_ids: Sequence[int],
    wer: str,
    *,
    jetzt: datetime | None = None,
) -> tuple[str, bytes]:
    """Name und Inhalt des PDF auf Abruf. Der erste genannte Lauf ist der Bezug.

    Unpassend wie pruefe_auswahl, sonst wie sammle_laeufe und als_pdf.
    """
    pruefe_auswahl(versuch_ids)
    laeufe = sammle_laeufe(sitzungen, versuch_ids)
    beigelegt = anhang(laeufe)
    namen = tuple(lauf.name for lauf in laeufe)
    pdf = als_pdf(
        als_tex(laeufe, beigelegt),
        Vergleichsangaben(namen, jetzt or datetime.now(UTC), wer),
        {t.datei: als_csv(t) for t in beigelegt},
    )
    return f"vergleich-{'-'.join(namen)}.pdf", pdf
