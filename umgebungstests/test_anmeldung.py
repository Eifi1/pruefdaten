"""Anmeldung über Keycloak an der laufenden Umgebung, so wie der Browser es macht.

Geprüft wird die Schnittstelle unter SCHNITTSTELLE_ADRESSE. In make entwicklung gibt es keinen
Anmeldedienst, dann entfallen diese Tests. In der Pipeline laufen sie gegen die Container.
"""

import base64
import hashlib
import html
import json
import os
import re
import secrets
import urllib.error
import urllib.request
from collections.abc import Callable
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

SCHNITTSTELLE = os.environ.get("SCHNITTSTELLE_ADRESSE", "http://localhost:9020")
ZURUECK = "http://localhost:8080/anmeldung"


def frage(weg: str, token: str | None = None, art: str = "GET") -> tuple[int, Any]:
    kopf = {"Authorization": f"Bearer {token}"} if token else {}
    anfrage = urllib.request.Request(SCHNITTSTELLE + weg, method=art, headers=kopf)
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return antwort.status, json.load(antwort)
    except urllib.error.HTTPError as fehler:
        return fehler.code, json.load(fehler)


@pytest.fixture(scope="module")
def dienst() -> dict[str, Any]:
    try:
        _, wie = frage("/api/anmeldung")
    except urllib.error.URLError:
        pytest.skip(f"Unter {SCHNITTSTELLE} läuft keine Schnittstelle")
    if wie["art"] != "oidc":
        pytest.skip("Diese Umgebung hat keinen Anmeldedienst (make entwicklung)")
    adresse = f"{wie['aussteller']}/.well-known/openid-configuration"
    with urllib.request.urlopen(adresse, timeout=30) as antwort:
        return {**wie, **json.load(antwort)}


class _NichtFolgen(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None


def tausche(dienst: dict[str, Any], **angaben: str) -> dict[str, Any]:
    daten = urlencode({"client_id": dienst["client"], **angaben}).encode()
    with urllib.request.urlopen(dienst["token_endpoint"], daten, timeout=30) as antwort:
        ergebnis: dict[str, Any] = json.load(antwort)
        return ergebnis


@pytest.fixture
def melde_an(dienst: dict[str, Any]) -> Callable[..., dict[str, Any]]:
    """Authorization Code Flow mit PKCE: Formular holen, absenden, Code gegen Token tauschen."""

    def anmelden(konto: str, kennwort: str = "nur-lokal") -> dict[str, Any]:
        geheim = secrets.token_urlsafe(48)
        abdruck = base64.urlsafe_b64encode(hashlib.sha256(geheim.encode()).digest())
        # Browser schicken sichere Cookies auch an http://localhost
        ablage = CookieJar(DefaultCookiePolicy(secure_protocols=("https", "http")))
        browser = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(ablage), _NichtFolgen()
        )
        frage = urlencode(
            {
                "client_id": dienst["client"],
                "response_type": "code",
                "scope": dienst["umfang"],
                "redirect_uri": ZURUECK,
                "state": "x",
                "code_challenge": abdruck.rstrip(b"=").decode(),
                "code_challenge_method": "S256",
            }
        )
        with browser.open(f"{dienst['authorization_endpoint']}?{frage}", timeout=30) as seite:
            formular = re.search(r'<form[^>]*action="([^"]+)"', seite.read().decode())
        assert formular is not None
        daten = urlencode({"username": konto, "password": kennwort}).encode()
        ziel = ""
        try:
            browser.open(html.unescape(formular[1]), daten, timeout=30).close()
        except urllib.error.HTTPError as weiter:
            ziel = weiter.headers.get("Location", "")
        if not ziel:
            raise PermissionError("Der Anmeldedienst hat abgelehnt")
        assert ziel.startswith(ZURUECK)
        return tausche(
            dienst,
            grant_type="authorization_code",
            code=parse_qs(urlsplit(ziel).query)["code"][0],
            redirect_uri=ZURUECK,
            code_verifier=geheim,
        )

    return anmelden


@pytest.mark.parametrize(
    ("konto", "name", "rollen"),
    [
        ("lea", "Lea Lesen", ["lesen"]),
        ("paul", "Paul Prüfer", ["lesen", "pruefen"]),
        ("frieda", "Frieda Fachverantwortung", ["fachverantwortung", "lesen"]),
        ("vera", "Vera Verwaltung", ["lesen", "verwaltung"]),
    ],
)
def test_jede_person_hat_nach_der_anmeldung_ihre_rollen(
    melde_an: Callable[..., dict[str, Any]], konto: str, name: str, rollen: list[str]
) -> None:
    status, ich = frage("/api/ich", melde_an(konto)["access_token"])

    assert (status, ich["name"], ich["rollen"]) == (200, name, rollen)
    assert ich["kennung"].startswith("3f0c1a52-")
    assert {g["rolle"] for g in ich["gruppen"]} == set(rollen)


def test_ohne_gruppe_kommt_man_nicht_hinein(melde_an: Callable[..., dict[str, Any]]) -> None:
    token = melde_an("otto")["access_token"]

    assert frage("/api/ich", token)[1]["rollen"] == []
    assert frage("/api/versuche", token)[0] == 403


def test_die_rolle_entscheidet_und_nur_das_zugriffstoken_gilt(
    melde_an: Callable[..., dict[str, Any]],
) -> None:
    lea = melde_an("lea")

    assert frage("/api/versuche", lea["access_token"])[0] == 200
    assert frage("/api/abgleiche", lea["access_token"], "POST")[0] == 403
    # Das ID-Token ist für die Oberfläche bestimmt, nicht für die Schnittstelle
    assert frage("/api/ich", lea["id_token"])[0] == 401
    assert frage("/api/ich", "lesen-nur-lokal-0000")[0] == 401
    with pytest.raises(PermissionError):
        melde_an("lea", "falsch")


def test_erneuern_gibt_ein_neues_token_und_verbraucht_das_alte(
    dienst: dict[str, Any], melde_an: Callable[..., dict[str, Any]]
) -> None:
    erstes = melde_an("paul")

    zweites = tausche(dienst, grant_type="refresh_token", refresh_token=erstes["refresh_token"])

    assert frage("/api/ich", zweites["access_token"])[1]["name"] == "Paul Prüfer"
    with pytest.raises(urllib.error.HTTPError):
        tausche(dienst, grant_type="refresh_token", refresh_token=erstes["refresh_token"])
