"""Wer etwas getan hat: ein Dienst oder eine angemeldete Person.

Ein Dienst («steuerung», «eingang») und der Aufruf von der Konsole sind nur ein Name. Eine
Person hat dazu die unveränderliche Kennung aus dem Anmeldedienst: Zwei Personen können gleich
heissen, und ein Name kann sich ändern. Gespeichert wird immer beides nebeneinander.
"""

from dataclasses import dataclass
from typing import Literal, get_args

# Was jemand darf. Zu jeder Meldung und jeder Freigabe gehört eine davon
type Rolle = Literal["lesen", "pruefen", "fachverantwortung", "verwaltung"]
ROLLEN: tuple[Rolle, ...] = get_args(Rolle.__value__)


@dataclass(frozen=True)
class Handelnd:
    name: str
    kennung: str
    rolle: Rolle | None = None  # die Rolle, mit der die Person das durfte


type Wer = str | Handelnd


def name_von(wer: Wer) -> str:
    return wer.name if isinstance(wer, Handelnd) else wer


def kennung_von(wer: Wer) -> str | None:
    return wer.kennung if isinstance(wer, Handelnd) else None


def rolle_von(wer: Wer) -> Rolle | None:
    return wer.rolle if isinstance(wer, Handelnd) else None
