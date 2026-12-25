"""Mitlesen: die Regelgüte eines Lastzyklus, während das Messprogramm ihn schreibt.

Welche Kanäle Soll und Ist sind, sagt die Vorgabe der Plattform (vorgaben/<Prüfstand>.json).
Bei jedem Durchlauf liest der Dienst nur die Werte, die seit dem letzten dazugekommen sind.
Laufende Summen ergeben R² und die grösste Abweichung über alles bisher Geschriebene, auch
bei Dateien von mehreren Gigabyte. Es sind dieselben Formeln wie in der Fachlogik; ein Test
über die Paketgrenzen vergleicht beide am Ende einer Datei.

Soll und Ist müssen in derselben Einheit stehen. R² und die Abweichung im Verhältnis zur
Amplitude hängen dann nicht von der Einheit ab.
"""

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from nptdms import TdmsFile

log = logging.getLogger(__name__)


@dataclass
class _Summen:
    """Was von einem Regelkreis bisher gelesen ist, als laufende Summen."""

    n: int = 0
    mittel: float = 0.0  # des Sollwerts
    m2: float = 0.0  # Summe der quadrierten Abstände des Sollwerts von seinem Mittel
    soll_quadrate: float = 0.0  # Summe der quadrierten Sollwerte, für «konstant»
    quadratsumme: float = 0.0  # Summe der quadrierten Abweichungen von Ist und Soll
    groesste: float = 0.0  # grösste Abweichung
    kleinster_soll: float = math.inf
    groesster_soll: float = -math.inf

    def nimm(self, soll: np.ndarray, ist: np.ndarray) -> None:
        """Nimmt neue Werte dazu. Mittel und Schwankung nach Chan, ohne Auslöschung."""
        soll = np.asarray(soll, dtype=np.float64)
        abweichung = np.asarray(ist, dtype=np.float64) - soll
        k = len(soll)
        if k == 0:
            return
        mittel_k = float(np.mean(soll))
        m2_k = float(np.sum((soll - mittel_k) ** 2))
        n = self.n + k
        delta = mittel_k - self.mittel
        self.m2 += m2_k + delta**2 * self.n * k / n
        self.mittel += delta * k / n
        self.n = n
        self.soll_quadrate += float(np.sum(soll**2))
        self.quadratsumme += float(np.sum(abweichung**2))
        self.groesste = max(self.groesste, float(np.max(np.abs(abweichung))))
        self.kleinster_soll = min(self.kleinster_soll, float(np.min(soll)))
        self.groesster_soll = max(self.groesster_soll, float(np.max(soll)))

    def ergebnis(self, name: str) -> dict[str, Any] | None:
        if self.n == 0:
            return None
        konstant = self.m2 <= 1e-12 * max(1.0, self.soll_quadrate)  # wie in der Fachlogik
        amplitude = (self.groesster_soll - self.kleinster_soll) / 2
        return {
            "regelkreis": name,
            "r2": None if konstant else 1 - self.quadratsumme / self.m2,
            "abweichung_anteil": self.groesste / amplitude if amplitude > 0 else None,
            "werte": self.n,
        }


class Mitlesen:
    """Merkt sich je vorläufiger Datei, wie weit sie gelesen ist."""

    def __init__(self) -> None:
        self._stand: dict[Path, dict[str, _Summen]] = {}

    def lies(self, pfad: Path, vorgabe: dict[str, Any]) -> list[dict[str, Any]]:
        """Liest, was seit dem letzten Mal dazukam, und gibt die Regelgüte bis jetzt."""
        kreise = vorgabe.get("regelkreise") or []
        summen = self._stand.setdefault(pfad, {k["name"]: _Summen() for k in kreise})
        try:
            with TdmsFile.open(pfad) as datei:
                gruppe = datei[vorgabe["gruppe"]]
                for kreis in kreise:
                    s = summen.setdefault(kreis["name"], _Summen())
                    soll, ist = gruppe[kreis["soll"]], gruppe[kreis["ist"]]
                    bis = min(len(soll), len(ist))
                    if bis > s.n:
                        s.nimm(soll.read_data(s.n, bis - s.n), ist.read_data(s.n, bis - s.n))
        except Exception as fehler:
            # Mitten in einem Stück gelesen, oder der Kanal fehlt: Was schon gelesen ist,
            # bleibt, der nächste Durchlauf liest weiter
            log.info("Mitlesen von %s: %s: %s", pfad.name, type(fehler).__name__, fehler)
        return [r for name, s in summen.items() if (r := s.ergebnis(name)) is not None]

    def vergiss_ausser(self, pfade: set[Path]) -> None:
        """Was nicht mehr vorläufig ist, ist fertig: Die Plattform rechnet es ganz."""
        for pfad in set(self._stand) - pfade:
            del self._stand[pfad]
