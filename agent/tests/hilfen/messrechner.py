"""Ein Messrechner im Kleinen: Ordner, Journal und ein nachgebildeter Speicher."""

import hashlib
import json
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pruefdaten_agent import schluessel_quittung
from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal

MORGEN = datetime(2026, 3, 4, 8, 0, tzinfo=UTC)


class Nachbildung:
    """Speicher im Arbeitsspeicher. Er prüft die Prüfsumme wie der echte."""

    def __init__(self) -> None:
        self.fassungen: dict[str, list[bytes]] = {}
        self.merkmale: dict[str, dict[str, str]] = {}
        self.gestoert = False
        self.gesperrt: tuple[str, ...] = ()  # Vorsätze, unter die nichts geschrieben werden kann

    def lege_ab(
        self, schluessel: str, pfad: Path, sha256: str, merkmale: dict[str, str] | None = None
    ) -> str:
        if self.gestoert:
            raise ConnectionError("Speicher nicht erreichbar")
        inhalt = pfad.read_bytes()
        if hashlib.sha256(inhalt).hexdigest() != sha256:
            raise ValueError("Prüfsumme passt nicht zum Inhalt")
        self.fassungen.setdefault(schluessel, []).append(inhalt)
        self.merkmale[schluessel] = merkmale or {}
        return f"v{len(self.fassungen[schluessel])}"

    def schreibe(self, schluessel: str, inhalt: bytes) -> None:
        if self.gestoert or schluessel.startswith(self.gesperrt or ("\0",)):
            raise ConnectionError("Speicher nicht erreichbar")
        self.fassungen[schluessel] = [inhalt]

    def lies(self, schluessel: str) -> bytes | None:
        if self.gestoert:
            raise ConnectionError("Speicher nicht erreichbar")
        vorhanden = self.fassungen.get(schluessel)
        return vorhanden[-1] if vorhanden else None

    def rohdaten(self) -> list[str]:
        return sorted(k for k in self.fassungen if k.startswith("rohdaten/"))

    def berichte(self) -> list[dict[str, Any]]:
        """Die Berichte des Übergabedienstes, der älteste zuerst."""
        return [
            json.loads(self.fassungen[k][-1])
            for k in sorted(self.fassungen)
            if k.startswith("berichte/")
        ]


class Messrechner:
    def __init__(self, wurzel: Path) -> None:
        self.ordner = wurzel / "P1"
        self.ordner.mkdir()
        self.speicher = Nachbildung()
        self.frei = 10**12
        self.einstellung = Einstellung(
            pruefstand="P1",
            ordner=self.ordner,
            journal=wurzel / "journal" / "P1.sqlite",
            endpunkt="",
            bucket="",
        )
        self.journal = Journal(self.einstellung.journal)

    def stelle_ein(self, **werte: object) -> None:
        self.einstellung = replace(self.einstellung, **werte)  # type: ignore[arg-type]

    @property
    def dienst(self) -> Uebergabe:
        return Uebergabe(self.einstellung, self.speicher, self.journal, lambda: self.frei)

    def schreibe(self, name: str, inhalt: bytes, wann: datetime = MORGEN) -> Path:
        """Legt eine Datei so in den Ordner, als hätte das Messprogramm sie dann geschrieben."""
        pfad = self.ordner / name
        pfad.write_bytes(inhalt)
        os.utime(pfad, (wann.timestamp(), wann.timestamp()))
        return pfad

    def quittiere(self, schluessel: str, inhalt: bytes, sha256: str | None = None) -> None:
        """Was die Plattform nach dem Verbuchen tut."""
        summe = hashlib.sha256(inhalt).hexdigest()
        quittung = json.dumps({"schluessel": schluessel, "sha256": sha256 or summe}).encode()
        self.speicher.schreibe(schluessel_quittung(schluessel, summe), quittung)

    def lokal(self) -> list[str]:
        return sorted(p.name for p in self.ordner.iterdir())


def spaeter(**dauer: float) -> datetime:
    return MORGEN + timedelta(**dauer)
