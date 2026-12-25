"""Hält die Regelgüte eines Lastzyklus die Grenzen? Für Überwachung und Prüfbericht gleich."""

from collections.abc import Mapping
from typing import Protocol

from pruefdaten_fachlogik.verzeichnis import REGELKREISE


class Grenzwerte(Protocol):
    @property
    def r2_mindestens(self) -> float: ...

    @property
    def abweichung_hoechstens(self) -> float: ...  # Anteil der Soll-Amplitude


# Die üblichen Grenzen. Ein Versuch kann eigene haben (buch.grenze).
UEBLICH: Mapping[str, Grenzwerte] = {r.name: r for r in REGELKREISE}


def verletzt(
    r2: float | None, abweichung_anteil: float | None, grenze: Grenzwerte
) -> tuple[bool, bool]:
    """Ob R² zu klein und ob die grösste Abweichung zu gross ist. Ohne Wert keins von beidem."""
    return (
        r2 is not None and r2 < grenze.r2_mindestens,
        abweichung_anteil is not None and abweichung_anteil > grenze.abweichung_hoechstens,
    )


def pruefe(
    regelkreis: str,
    r2: float | None,
    abweichung_anteil: float | None,
    grenzen: Mapping[str, Grenzwerte] = UEBLICH,
) -> str | None:
    """Was an der Regelgüte eines Lastzyklus die Grenze verletzt, in Worten. None, wenn nichts."""
    grenze = grenzen.get(regelkreis)
    if grenze is None:
        return None
    r2_verletzt, abweichung_verletzt = verletzt(r2, abweichung_anteil, grenze)
    teile = []
    if r2_verletzt:
        teile.append(f"R² {r2:.4f} unter {grenze.r2_mindestens:.4f}")
    if abweichung_verletzt and abweichung_anteil is not None:
        teile.append(
            f"grösste Abweichung {100 * abweichung_anteil:.1f} % der Amplitude, "
            f"erlaubt {100 * grenze.abweichung_hoechstens:.1f} %"
        )
    return f"{regelkreis}: {', '.join(teile)}" if teile else None
