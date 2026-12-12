"""Bringt eine Datenbank auf einen Stand des Schemas."""

import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config

from pruefdaten_datenbank.modelle import BUCH, KENNWERTE
from pruefdaten_datenbank.verbindung import adresse

MIGRATIONEN = Path(__file__).parent / "migrationen"
BEREICHE = {BUCH, KENNWERTE}


def nur_eigene_bereiche(name: str | None, art: str, _eltern: object) -> bool:
    """Beim Vergleich mit dem Modell zählen nur die beiden eigenen Bereiche."""
    return art != "schema" or name in BEREICHE or name is None


def einstellung(ziel: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONEN))
    cfg.attributes["adresse"] = ziel or adresse()
    return cfg


def auf_stand(ziel: str | None = None, stand: str = "head") -> None:
    command.upgrade(einstellung(ziel), stand)


def zurueck(ziel: str | None = None, stand: str = "base") -> None:
    command.downgrade(einstellung(ziel), stand)


def main() -> None:
    ap = argparse.ArgumentParser(description="Schema der Datenbank auf einen Stand bringen.")
    ap.add_argument("--stand", default="head", help="Ziel der Migration (head)")
    ap.add_argument("--zurueck", action="store_true", help="abbauen statt aufbauen")
    a = ap.parse_args()
    if a.zurueck:
        zurueck(stand=a.stand if a.stand != "head" else "base")
    else:
        auf_stand(stand=a.stand)
