"""Was eine Fassung des Vergleichsberichts festhält, und was sich seit der letzten änderte."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from pruefdaten_plattform.pruefbericht.laufvergleich.laeufe import Lauf
from pruefdaten_plattform.pruefbericht.laufvergleich.tabellen import hinweise, kennwerte, kopfdaten


def kennung(nummer: int) -> str:
    """So heisst ein abgelegter Vergleich überall: VB-0001."""
    return f"VB-{nummer:04d}"


@dataclass(frozen=True)
class Abweichung:
    was: str
    lauf: str
    vorher: str
    jetzt: str


@dataclass(frozen=True)
class SeitDerLetzten:
    """Was der Vergleich anders zeigt als in seiner letzten freigegebenen Fassung."""

    nummer: int
    freigegeben_am: str
    freigegeben_von: str
    werte_gleich: bool  # alle Kennwerte, so wie sie in der Tabelle stehen
    angaben: list[Abweichung] = field(default_factory=list)
    werte: list[Abweichung] = field(default_factory=list)


def inhalt_des_vergleichs(laeufe: Sequence[Lauf]) -> dict[str, Any]:
    """Was zu einer Fassung abgelegt wird, damit die nächste sich damit vergleichen kann."""
    return {
        "laeufe": [{"name": lauf.name, "grundlage": lauf.daten.grundlage} for lauf in laeufe],
        "kopfdaten": [asdict(z) for z in kopfdaten(laeufe)],
        "kennwerte": [asdict(z) for z in kennwerte(laeufe)],
        "hinweise": [h.text for h in hinweise(laeufe)],
    }


def _abweichungen(alt: dict[str, Any], neu: dict[str, Any], teil: str) -> list[Abweichung]:
    """Zelle für Zelle. Die Läufe und ihre Reihenfolge sind in jeder Fassung dieselben."""
    vorher, jetzt = (
        {z["was"]: [c["text"] for c in z["zellen"]] for z in d[teil]} for d in (alt, neu)
    )
    leer = ["–"] * len(neu["laeufe"])
    return [
        Abweichung(was, lauf["name"], a, b)
        for was in dict.fromkeys([*jetzt, *vorher])
        for lauf, a, b in zip(
            neu["laeufe"], vorher.get(was, leer), jetzt.get(was, leer), strict=True
        )
        if a != b
    ]


def seit_der_letzten(
    alt: dict[str, Any],
    neu: dict[str, Any],
    nummer: int,
    freigegeben_am: str,
    freigegeben_von: str,
) -> SeitDerLetzten:
    werte = _abweichungen(alt, neu, "kennwerte")
    return SeitDerLetzten(
        nummer=nummer,
        freigegeben_am=freigegeben_am,
        freigegeben_von=freigegeben_von,
        werte_gleich=not werte,
        angaben=_abweichungen(alt, neu, "kopfdaten"),
        werte=werte,
    )
