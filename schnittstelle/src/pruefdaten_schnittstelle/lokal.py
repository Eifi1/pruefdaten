"""Vier erfundene Personen statt eines Anmeldedienstes. Nur in der lokalen Entwicklung.

Die Oberfläche bekommt ihre Zugänge ohne Anmeldung und wechselt damit in der Leiste die Person.
Darum braucht das Verfahren drei Dinge:

  SCHNITTSTELLE_PERSONENWECHSEL=ja   setzt nur make entwicklung. Die Zugänge allein genügen
                                     nicht: Früher waren sie Kennwörter, und wer eine solche
                                     Einstellung übernimmt, soll sie nicht unbemerkt offenlegen
  eine Datenbank auf diesem Rechner  sonst startet die Schnittstelle nicht
  eine Anfrage von diesem Rechner    nur ihr nennt die Schnittstelle die Zugänge
"""

import hmac
import ipaddress
import json
from collections.abc import Mapping

from sqlalchemy import make_url

from pruefdaten_plattform.handelnd import ROLLEN
from pruefdaten_schnittstelle.zugang import NichtAngemeldet, Person, Verfahren

EINSTELLUNG = "SCHNITTSTELLE_ZUGAENGE"
SCHALTER = "SCHNITTSTELLE_PERSONENWECHSEL"
_DIESER_RECHNER = {"localhost", "127.0.0.1", "::1"}


def pruefe_ob_lokal(datenbank: str, schalter: str | None) -> None:
    """SystemExit, wenn die erfundenen Personen hier nicht gelten dürfen."""
    if schalter != "ja":
        raise SystemExit(
            f"{EINSTELLUNG} gilt nur in der lokalen Entwicklung (make entwicklung, {SCHALTER}=ja): "
            "Die Zugänge gehen dort ohne Anmeldung an die Oberfläche. Im Betrieb meldet ein "
            "Anmeldedienst an (SCHNITTSTELLE_OIDC_AUSSTELLER)"
        )
    if make_url(datenbank).host not in _DIESER_RECHNER:
        raise SystemExit(
            f"{EINSTELLUNG} geht nur mit einer Datenbank auf diesem Rechner. Im Betrieb meldet "
            "ein Anmeldedienst an (SCHNITTSTELLE_OIDC_AUSSTELLER)"
        )


def von_diesem_rechner(absender: str | None) -> bool:
    """Ob eine Anfrage von diesem Rechner kommt, also etwa vom Entwicklungsserver der Oberfläche."""
    try:
        adresse = ipaddress.ip_address(absender or "")
    except ValueError:
        return False
    return (getattr(adresse, "ipv4_mapped", None) or adresse).is_loopback


def personen_aus(einstellung: str) -> dict[str, Person]:
    """Liest {"<Zugang>": {"name": "…", "kennung": "…", "rollen": ["lesen"]}}."""
    personen: dict[str, Person] = {}
    for zugang, angaben in json.loads(einstellung).items():
        rollen = frozenset(angaben["rollen"])
        unbekannt = rollen - set(ROLLEN)
        if unbekannt:
            raise ValueError(
                f"Unbekannte Rolle bei {angaben['name']}: {', '.join(sorted(unbekannt))}"
            )
        if len(zugang) < 16:
            raise ValueError(f"Der Zugang von {angaben['name']} ist kürzer als 16 Zeichen")
        personen[zugang] = Person(angaben["name"], rollen, angaben["kennung"])
    return personen


def verfahren(personen: Mapping[str, Person]) -> Verfahren:
    def pruefe(zugang: str) -> Person:
        gefunden = None
        for bekannt, wer in personen.items():
            # Alle vergleichen, damit die Dauer nichts über einen Treffer verrät
            if hmac.compare_digest(bekannt.encode(), zugang.encode()):
                gefunden = wer
        if gefunden is None:
            raise NichtAngemeldet("Nicht angemeldet")
        return gefunden

    return Verfahren(art="lokal", pruefe=pruefe, personen=personen)
