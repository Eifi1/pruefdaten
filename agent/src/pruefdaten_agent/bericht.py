"""Was ein Durchlauf des Übergabedienstes getan hat und was nicht ging."""

import os
from dataclasses import dataclass, field
from datetime import UTC, datetime


def text_zu(fehler: Exception) -> str:
    return f"{type(fehler).__name__}: {fehler}"


def fertig_seit(geaendert: float) -> str:
    return datetime.fromtimestamp(geaendert, UTC).isoformat()


@dataclass
class Bericht:
    hochgeladen: list[str] = field(default_factory=list)
    uebergangen: list[str] = field(default_factory=list)  # gleicher Inhalt war schon übergeben
    bestaetigt: list[str] = field(default_factory=list)
    geloescht: list[str] = field(default_factory=list)
    gemeldet: list[str] = field(default_factory=list)
    entschieden: dict[str, str] = field(default_factory=dict)  # Datei -> ausgeführter Entscheid
    berichtet: int = 0  # so viele Ereignisse gingen an die Buchführung
    fehler: dict[str, str] = field(default_factory=dict)
    # Fertige Dateien, die nicht hochgingen, mit Grund. Das Lebenszeichen nennt sie.
    wartend: list[dict[str, object]] = field(default_factory=list)

    def wartet(self, name: str, stand: os.stat_result, fehler: Exception) -> None:
        """Eine fertige Datei ging nicht hoch. Der nächste Durchlauf versucht es wieder."""
        self.fehler[name] = text_zu(fehler)
        self.wartend.append(
            {
                "datei": name,
                "fertig_seit": fertig_seit(stand.st_mtime),
                "groesse_byte": stand.st_size,
                "fehler": self.fehler[name],
            }
        )
