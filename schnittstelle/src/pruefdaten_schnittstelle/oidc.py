"""Anmeldung über OpenID Connect: prüft das Token und übersetzt Gruppen in Rollen.

Die Oberfläche leitet zum Anmeldedienst weiter und schickt danach bei jeder Anfrage dessen
Zugriffstoken mit. Hier wird es geprüft (Signatur, Aussteller, Empfänger, Ablauf), gelesen und
nirgends gespeichert. Ein Passwort sieht die Plattform nie.

Welcher Anmeldedienst es ist, steht nur in der Einstellung:

  SCHNITTSTELLE_OIDC_AUSSTELLER       Adresse des Anmeldedienstes. Schaltet das Verfahren ein
  SCHNITTSTELLE_OIDC_CLIENT           als wer sich die Oberfläche dort meldet
  SCHNITTSTELLE_OIDC_EMPFAENGER       für wen das Token gelten muss («aud»): diese Schnittstelle
  SCHNITTSTELLE_OIDC_ZUORDNUNG        {"<Gruppe>": "<Rolle>"}
  SCHNITTSTELLE_OIDC_ROLLENFELD       Feld mit den Gruppen oder App-Rollen (groups)
  SCHNITTSTELLE_OIDC_KENNUNGSFELD     Feld mit der unveränderlichen Kennung (sub). Mehrere mit
                                      Komma, etwa tid,oid
  SCHNITTSTELLE_OIDC_NAMENSFELD       Feld mit dem Namen (name)
  SCHNITTSTELLE_OIDC_UMFANG           was die Oberfläche beantragt (openid profile)
  SCHNITTSTELLE_OIDC_TOKENAUSSTELLER  falls das Token einen anderen Aussteller nennt
  SCHNITTSTELLE_OIDC_SCHLUESSEL       falls die Schnittstelle die Schlüssel unter einer anderen
                                      Adresse holt, als der Anmeldedienst angibt

Aussteller und Schlüsseladresse brauchen https. Ohne geht es nur zum Ausprobieren: mit einem
Anmeldedienst unter localhost, wie in den Containern.
"""

import json
import threading
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import jwt

from pruefdaten_plattform.handelnd import ROLLEN, Rolle
from pruefdaten_schnittstelle.zugang import (
    DienstNichtErreichbar,
    NichtAngemeldet,
    Person,
    Verfahren,
)

VORSATZ = "SCHNITTSTELLE_OIDC_"
# Nur Verfahren mit öffentlichem Schlüssel, fest vorgegeben: Was im Token steht, zählt nicht
SIGNATUREN = ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512")
UHREN_ABWEICHUNG_S = 30
SCHLUESSEL_GELTEN_S = 3600  # so lange übersteht die Schnittstelle einen Ausfall des Dienstes
FRIST_S = 5
NAME_HOECHSTENS, KENNUNG_HOECHSTENS = 100, 255  # so viel Platz hat die Buchführung


@dataclass(frozen=True)
class Einstellung:
    aussteller: str
    client: str
    empfaenger: str
    zuordnung: Mapping[str, Rolle]
    rollenfeld: str = "groups"
    kennungsfelder: tuple[str, ...] = ("sub",)
    namensfeld: str = "name"
    umfang: str = "openid profile"
    tokenaussteller: str | None = None
    schluessel: str | None = None


def _mit_https(adresse: str) -> bool:
    return urlsplit(adresse).scheme == "https"


def einstellung_aus(umgebung: Mapping[str, str]) -> Einstellung:
    """SystemExit, wenn etwas fehlt oder nicht sein darf: Dann startet die Schnittstelle nicht."""

    def wert(name: str, sonst: str | None = None) -> str:
        gelesen = umgebung.get(VORSATZ + name, "").strip() or sonst
        if gelesen is None:
            raise SystemExit(f"{VORSATZ}{name} ist nicht gesetzt")
        return gelesen

    aussteller = wert("AUSSTELLER")
    zum_ausprobieren = urlsplit(aussteller).hostname in ("localhost", "127.0.0.1")
    if not _mit_https(aussteller) and not zum_ausprobieren:
        raise SystemExit(f"{VORSATZ}AUSSTELLER braucht https, sonst liesse sich alles mitlesen")
    schluessel = umgebung.get(VORSATZ + "SCHLUESSEL", "").strip() or None
    # Ein Anmeldedienst unter localhost ist kein Betrieb: Dort darf die Schnittstelle die
    # Schlüssel auch im Netz der Container holen
    if schluessel and not _mit_https(schluessel) and _mit_https(aussteller):
        raise SystemExit(
            f"{VORSATZ}SCHLUESSEL braucht https: Wer die Schlüssel unterschieben kann, stellt "
            "sich jedes Token selbst aus"
        )
    try:
        zuordnung = json.loads(wert("ZUORDNUNG"))
    except json.JSONDecodeError as fehler:
        raise SystemExit(f"{VORSATZ}ZUORDNUNG ist kein JSON: {fehler}") from fehler
    if not isinstance(zuordnung, dict) or not zuordnung or set(zuordnung.values()) - set(ROLLEN):
        raise SystemExit(f"{VORSATZ}ZUORDNUNG muss Gruppen auf {', '.join(ROLLEN)} abbilden")
    return Einstellung(
        aussteller=aussteller,
        client=wert("CLIENT"),
        empfaenger=wert("EMPFAENGER"),
        zuordnung=zuordnung,
        rollenfeld=wert("ROLLENFELD", "groups"),
        kennungsfelder=tuple(f.strip() for f in wert("KENNUNGSFELD", "sub").split(",")),
        namensfeld=wert("NAMENSFELD", "name"),
        umfang=wert("UMFANG", "openid profile"),
        tokenaussteller=umgebung.get(VORSATZ + "TOKENAUSSTELLER", "").strip() or None,
        schluessel=schluessel,
    )


class _Schluessel:
    """Die öffentlichen Schlüssel des Anmeldedienstes, erst bei der ersten Anfrage geholt.

    So startet die Schnittstelle auch, wenn der Anmeldedienst noch nicht läuft. Ein neuer
    Schlüssel wird nachgeladen, sobald ein Token ihn nennt, aber höchstens alle 30 Sekunden.
    """

    def __init__(self, e: Einstellung) -> None:
        self._e = e
        self._sperre = threading.Lock()
        self._client: jwt.PyJWKClient | None = None

    def _adresse(self) -> str:
        if self._e.schluessel:
            return self._e.schluessel
        ziel = f"{self._e.aussteller.rstrip('/')}/.well-known/openid-configuration"
        try:
            with urllib.request.urlopen(ziel, timeout=FRIST_S) as antwort:
                return str(json.load(antwort)["jwks_uri"])
        except (OSError, ValueError, KeyError, TypeError) as fehler:
            raise DienstNichtErreichbar("Der Anmeldedienst antwortet nicht") from fehler

    def zu(self, token: str) -> jwt.PyJWK:
        with self._sperre:
            if self._client is None:
                self._client = jwt.PyJWKClient(
                    self._adresse(), lifespan=SCHLUESSEL_GELTEN_S, timeout=FRIST_S
                )
        try:
            return self._client.get_signing_key_from_jwt(token)
        except jwt.PyJWKClientConnectionError as fehler:
            raise DienstNichtErreichbar("Der Anmeldedienst antwortet nicht") from fehler


def _gruppen(wert: object) -> tuple[str, ...]:
    """Manche Dienste schicken bei einer einzigen Gruppe einen Text statt einer Liste."""
    liste = [wert] if isinstance(wert, str) else wert if isinstance(wert, list) else []
    return tuple(sorted({g for g in liste if isinstance(g, str)}))


def person_aus(e: Einstellung, felder: Mapping[str, Any]) -> Person:
    """Liest die Person aus einem schon geprüften Token."""
    teile = [felder.get(f) for f in e.kennungsfelder]
    kennung = "/".join(t for t in teile if isinstance(t, str) and t)
    if not all(isinstance(t, str) and t for t in teile) or len(kennung) > KENNUNG_HOECHSTENS:
        raise NichtAngemeldet("Das Token nennt keine brauchbare Kennung der Person")
    name = felder.get(e.namensfeld)
    gruppen = _gruppen(felder.get(e.rollenfeld))
    return Person(
        name=(name if isinstance(name, str) and name.strip() else kennung)[:NAME_HOECHSTENS],
        rollen=frozenset(e.zuordnung[g] for g in gruppen if g in e.zuordnung),
        kennung=kennung,
        gruppen=gruppen,
        gilt_bis=datetime.fromtimestamp(int(felder["exp"]), UTC),
    )


def verfahren(e: Einstellung) -> Verfahren:
    schluessel = _Schluessel(e)

    def pruefe(token: str) -> Person:
        try:
            felder = jwt.decode(
                token,
                schluessel.zu(token),
                algorithms=SIGNATUREN,
                audience=e.empfaenger,
                issuer=e.tokenaussteller or e.aussteller,
                leeway=UHREN_ABWEICHUNG_S,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.ExpiredSignatureError as fehler:
            raise NichtAngemeldet("Die Anmeldung ist abgelaufen") from fehler
        except jwt.PyJWTError as fehler:
            raise NichtAngemeldet("Nicht angemeldet") from fehler
        return person_aus(e, felder)

    return Verfahren(
        art="oidc",
        pruefe=pruefe,
        aussteller=e.aussteller,
        client=e.client,
        umfang=e.umfang,
        zuordnung=e.zuordnung,
    )
