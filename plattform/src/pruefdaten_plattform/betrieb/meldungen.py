"""Wo jemand hinsehen muss, und wer.

Fachliches geht an die Rolle «pruefen», Technisches an «verwaltung», Freigaben an
«fachverantwortung». Jede Funktion hier macht aus einer Quelle ihre Meldungen, ohne Datenbank.
Abgelegt wird keine Meldung: Sie besteht, solange ihr Grund besteht.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Literal, Protocol

from pydantic import BaseModel

from pruefdaten_plattform import dateiname
from pruefdaten_plattform.betrieb.messrechner import LiegenGeblieben, Messrechner
from pruefdaten_plattform.betrieb.profillauf import Profillauf
from pruefdaten_plattform.handelnd import Rolle

OHNE_KONTAKT = timedelta(hours=1)  # so lange darf ein Messrechner schweigen
ABGLEICH_FAELLIG = timedelta(hours=1)

type Meldungsart = Literal[
    "quarantaene",
    "liegen_geblieben",
    "fehlgeschlagen",
    "messrechner",
    "nicht_hochgeladen",
    "profil_stockt",
    "regelguete_laufend",
    "regelguete",
    "fehlt_im_speicher",
    "abgleich",
    "freigabe",
    "pruefbericht",
    "vergleichsbericht",
    "vergleich_ueberholt",
    "weitergabe",
]


class Meldung(BaseModel):
    """Etwas, wo jemand hinsehen muss. Abgeleitet aus dem Stand, nicht eigens gespeichert."""

    art: Meldungsart
    zustaendig: Rolle  # die Rolle, an die die Meldung geht
    text: str
    verweis: str  # Seite der Oberfläche, auf der sich die Sache klären lässt
    seit: datetime | None


class InQuarantaene(Protocol):
    id: int
    schluessel: str
    quarantaene_grund: str | None
    eingegangen_am: datetime


class Gescheitert(Protocol):
    datei_id: int
    schluessel: str
    fehler: str
    fehler_am: datetime | None


def aus_der_quarantaene(dateien: Iterable[InQuarantaene]) -> list[Meldung]:
    return [
        Meldung(
            art="quarantaene",
            zustaendig="pruefen",
            text=f"{dateiname(d.schluessel)}: {d.quarantaene_grund}",
            verweis=f"/dateien/{d.id}",
            seit=d.eingegangen_am,
        )
        for d in dateien
    ]


def zu_liegen_gebliebenen(offene: Iterable[LiegenGeblieben]) -> list[Meldung]:
    return [
        Meldung(
            art="liegen_geblieben",
            zustaendig="pruefen",
            text=f"{g.pruefstand}: {g.datei} ist liegen geblieben, übergeben oder verwerfen?",
            verweis="/",
            seit=g.gemeldet_am,
        )
        for g in offene
        if g.entscheid is None
    ]


def zu_gescheiterten(dateien: Iterable[Gescheitert]) -> list[Meldung]:
    return [
        Meldung(
            art="fehlgeschlagen",
            zustaendig="verwaltung",
            text=f"{dateiname(f.schluessel)}: {f.fehler}",
            verweis=f"/dateien/{f.datei_id}",
            seit=f.fehler_am,
        )
        for f in dateien
    ]


def ohne_kontakt(rechner: Messrechner, jetzt: datetime) -> bool:
    return rechner.letzter_kontakt is None or jetzt - rechner.letzter_kontakt > OHNE_KONTAKT


def zu_messrechnern(rechner: Iterable[Messrechner], jetzt: datetime) -> list[Meldung]:
    meldungen = []
    for r in rechner:
        if ohne_kontakt(r, jetzt):
            text = (
                f"Das Lebenszeichen des Messrechners von {r.pruefstand} lässt sich nicht lesen"
                if r.unlesbar
                else f"Der Messrechner von {r.pruefstand} meldet sich nicht"
            )
            meldungen.append(
                Meldung(
                    art="messrechner",
                    zustaendig="verwaltung",
                    text=text,
                    verweis="/",
                    seit=r.letzter_kontakt,
                )
            )
        elif r.wartet_auf_hochladen:
            aelteste = r.wartend[0] if r.wartend else None
            meldungen.append(
                Meldung(
                    art="nicht_hochgeladen",
                    zustaendig="verwaltung",
                    text=f"{r.pruefstand}: {r.wartet_auf_hochladen} fertige Dateien "
                    "gehen nicht hoch" + (f", zuletzt «{aelteste.fehler}»" if aelteste else ""),
                    verweis="/",
                    seit=aelteste.fertig_seit if aelteste else None,
                )
            )
    return meldungen


def zu_profillaeufen(laeufe: Iterable[Profillauf]) -> list[Meldung]:
    return [meldung for lauf in laeufe for meldung in _zum_profillauf(lauf)]


def _zum_profillauf(lauf: Profillauf) -> Iterable[Meldung]:
    if lauf.zustand == "stockt":
        yield Meldung(
            art="profil_stockt",
            zustaendig="pruefen",
            text=f"{lauf.versuch} auf {lauf.pruefstand} stockt, Lastzyklus "
            f"{lauf.letzter_lastzyklus} von {lauf.lastzyklen_geplant or '?'}",
            verweis=f"/versuche/{lauf.versuch_id}",
            seit=lauf.seit,
        )
    if lauf.laufend and lauf.laufend.verletzt:
        yield Meldung(
            art="regelguete_laufend",
            zustaendig="pruefen",
            text=f"{lauf.versuch}, {lauf.laufend.datei} läuft noch: {lauf.laufend.verletzt}",
            verweis=f"/versuche/{lauf.versuch_id}",
            seit=lauf.laufend.geaendert,
        )
    # Nur der jüngste Lastzyklus: Was früher war und seither wieder stimmt, steht am Versuch
    for u in lauf.juengste_ueberschreitungen[:1]:
        if u.lastzyklus == lauf.letzter_lastzyklus:
            yield Meldung(
                art="regelguete",
                zustaendig="pruefen",
                text=f"{lauf.versuch}, Lastzyklus {u.lastzyklus}: {u.text}",
                verweis=f"/dateien/{u.datei_id}",
                seit=lauf.letzter_start,
            )


def zu_fehlenden(anzahl: int) -> list[Meldung]:
    if not anzahl:
        return []
    return [
        Meldung(
            art="fehlt_im_speicher",
            zustaendig="verwaltung",
            text=f"{anzahl} verbuchte Dateien fehlen im Speicher",
            verweis="/dateien?status=geloescht",
            seit=None,
        )
    ]


def zum_abgleich(
    letzter: datetime | None, erste_datei: datetime | None, jetzt: datetime
) -> list[Meldung]:
    """Fällig ist der Abgleich eine Stunde nach dem letzten Lauf. Ohne jeden Lauf zählt die
    erste Datei: Eine frisch aufgesetzte Umgebung meldet nicht gleich einen Ausfall."""
    zuletzt = letzter or erste_datei
    if zuletzt is None or jetzt - zuletzt <= ABGLEICH_FAELLIG:
        return []
    return [
        Meldung(
            art="abgleich",
            zustaendig="verwaltung",
            text="Der Abgleich ist seit über einer Stunde nicht gelaufen. Läuft die Steuerung?",
            verweis="/",
            seit=letzter,
        )
    ]


def zur_rechenvorschrift(version: str, *, freigegeben: bool, geprueft: int) -> list[Meldung]:
    if freigegeben or not geprueft:
        return []
    return [
        Meldung(
            art="freigabe",
            zustaendig="fachverantwortung",
            text=f"Rechenvorschrift {version} ist nicht freigegeben",
            verweis="/rechenvorschriften",
            seit=None,
        )
    ]


def zum_entwurf(versuch_id: int, versuch: str, nummer: int, erstellt_am: datetime) -> Meldung:
    return Meldung(
        art="pruefbericht",
        zustaendig="fachverantwortung",
        text=f"{versuch}: Prüfbericht, Fassung {nummer} wartet auf die Freigabe",
        verweis=f"/versuche/{versuch_id}",
        seit=erstellt_am,
    )


def zum_vergleichsentwurf(
    vergleich_id: int, kennung: str, nummer: int, erstellt_am: datetime
) -> Meldung:
    return Meldung(
        art="vergleichsbericht",
        zustaendig="fachverantwortung",
        text=f"{kennung}: Vergleichsbericht, Fassung {nummer} wartet auf die Freigabe",
        verweis=f"/vergleiche/{vergleich_id}",
        seit=erstellt_am,
    )


def zum_ueberholten_vergleich(vergleich_id: int, kennung: str) -> Meldung:
    return Meldung(
        art="vergleich_ueberholt",
        zustaendig="pruefen",
        text=f"{kennung} ging an Kunden und ist überholt, eine neue Fassung fehlt",
        verweis=f"/vergleiche/{vergleich_id}",
        seit=None,
    )


def zur_weitergabe(
    name: str, verweis: str, empfaenger: str, *, hat: int | None, gilt: int, seit: datetime | None
) -> Meldung:
    """Ein Kunde arbeitet noch mit einer älteren Fassung."""
    stand = f"hat Fassung {hat}" if hat else "hat keine Fassung"
    return Meldung(
        art="weitergabe",
        zustaendig="pruefen",
        text=f"{name}: {empfaenger} {stand}, gültig ist Fassung {gilt}",
        verweis=verweis,
        seit=seit,
    )
