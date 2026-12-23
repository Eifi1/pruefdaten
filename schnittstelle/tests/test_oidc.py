"""Das Token des Anmeldedienstes: Was gilt, was nicht, und wer dahintersteht."""

import base64
import hashlib
import hmac
import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from pruefdaten_schnittstelle import oidc
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import NichtAngemeldet

SCHLUESSEL = rsa.generate_private_key(public_exponent=65537, key_size=2048)
FREMDER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class Dienst:
    """Ein Anmeldedienst, der nur seine Schlüssel herausgibt."""

    def __init__(self) -> None:
        self.kennungen = ["eins"]
        self.anfragen: list[str] = []
        dienst = self

        class Antwort(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                dienst.anfragen.append(self.path)
                inhalt = (
                    {"jwks_uri": f"{dienst.adresse}/schluessel"}
                    if self.path.endswith("openid-configuration")
                    else {"keys": [dienst.oeffentlich(k) for k in dienst.kennungen]}
                )
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(inhalt).encode())

            def log_message(self, *_: object) -> None: ...

        self.server = HTTPServer(("127.0.0.1", 0), Antwort)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @staticmethod
    def oeffentlich(kennung: str) -> dict[str, Any]:
        jwk: dict[str, Any] = json.loads(
            jwt.algorithms.RSAAlgorithm.to_jwk(SCHLUESSEL.public_key())
        )
        return jwk | {"kid": kennung, "use": "sig", "alg": "RS256"}


@pytest.fixture
def dienst() -> Iterator[Dienst]:
    laufend = Dienst()
    yield laufend
    laufend.server.shutdown()
    laufend.server.server_close()


def einstellung(dienst: Dienst, **weitere: str) -> oidc.Einstellung:
    return oidc.einstellung_aus(
        {
            "SCHNITTSTELLE_OIDC_AUSSTELLER": dienst.adresse,
            "SCHNITTSTELLE_OIDC_CLIENT": "oberflaeche",
            "SCHNITTSTELLE_OIDC_EMPFAENGER": "schnittstelle",
            "SCHNITTSTELLE_OIDC_ZUORDNUNG": json.dumps(
                {"labor-lesen": "lesen", "labor-pruefen": "pruefen"}
            ),
        }
        | {f"SCHNITTSTELLE_OIDC_{k}": v for k, v in weitere.items()}
    )


def felder(dienst: Dienst, **andere: Any) -> dict[str, Any]:
    return {
        "iss": dienst.adresse,
        "aud": "schnittstelle",
        "exp": int(time.time()) + 300,
        "sub": "3f0c",
        "name": "Paul Prüfer",
        "groups": ["labor-lesen", "labor-pruefen", "kantine"],
    } | andere


def token(inhalt: dict[str, Any], schluessel: Any = SCHLUESSEL, kid: str = "eins") -> str:
    return jwt.encode(inhalt, schluessel, algorithm="RS256", headers={"kid": kid})


def test_gruppen_werden_zu_rollen_und_unbekannte_zaehlen_nicht(dienst: Dienst) -> None:
    verfahren = oidc.verfahren(einstellung(dienst))
    api = TestClient(anwendung(None, None, "", verfahren))  # type: ignore[arg-type]
    kopf = {"Authorization": f"Bearer {token(felder(dienst))}"}

    ich = api.get("/api/ich", headers=kopf).json()

    assert (ich["name"], ich["kennung"], ich["rollen"]) == (
        "Paul Prüfer",
        "3f0c",
        ["lesen", "pruefen"],
    )
    assert {"name": "kantine", "rolle": None} in ich["gruppen"]
    assert api.post("/api/abgleiche", headers=kopf).status_code == 403


def test_ohne_passende_gruppe_gibt_es_keinen_zugang(dienst: Dienst) -> None:
    verfahren = oidc.verfahren(einstellung(dienst))
    api = TestClient(anwendung(None, None, "", verfahren))  # type: ignore[arg-type]
    keine: tuple[Any, ...] = (["kantine"], [], None)
    for gruppen in keine:
        kopf = {"Authorization": f"Bearer {token(felder(dienst, groups=gruppen))}"}
        assert api.get("/api/ich", headers=kopf).json()["rollen"] == []
        assert api.get("/api/regeln", headers=kopf).status_code == 403


def test_was_nicht_stimmt_gilt_nicht(dienst: Dienst) -> None:
    pruefe = oidc.verfahren(einstellung(dienst)).pruefe
    gut = felder(dienst)
    ohne_ablauf = {k: v for k, v in gut.items() if k != "exp"}
    oeffentlich = SCHLUESSEL.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    kopf, _, unterschrift = token(gut).split(".")
    mehr = base64.urlsafe_b64encode(
        json.dumps(gut | {"groups": ["labor-verwaltung"]}).encode()
    ).decode()
    # Der öffentliche Schlüssel als gemeinsames Geheimnis: PyJWT weigert sich, das zu erzeugen
    teile = [
        base64.urlsafe_b64encode(json.dumps(t).encode()).rstrip(b"=")
        for t in ({"alg": "HS256", "kid": "eins"}, gut)
    ]
    mit_hs256 = b".".join(
        [
            *teile,
            base64.urlsafe_b64encode(
                hmac.digest(oeffentlich, b".".join(teile), hashlib.sha256)
            ).rstrip(b"="),
        ]
    ).decode()

    falsche = {
        "fremder Schlüssel": token(gut, FREMDER),
        "unbekannter Schlüssel": token(gut, kid="zwei"),
        "anderer Aussteller": token(gut | {"iss": "https://anderswo.example.com"}),
        "für die Oberfläche statt die Schnittstelle": token(gut | {"aud": "oberflaeche"}),
        "abgelaufen": token(gut | {"exp": int(time.time()) - 60}),
        "ohne Ablauf": token(ohne_ablauf),
        "ohne Kennung": token({k: v for k, v in gut.items() if k != "sub"}),
        "ohne Unterschrift": jwt.encode(gut, "", algorithm="none", headers={"kid": "eins"}),
        "gemeinsames Geheimnis": mit_hs256,
        "verändert": f"{kopf}.{mehr.rstrip('=')}.{unterschrift}",
        "kein Token": "geraten",
    }
    for was, falsch in falsche.items():
        try:
            pruefe(falsch)
        except NichtAngemeldet:
            continue
        pytest.fail(f"Gilt, obwohl: {was}")
    assert pruefe(token(gut)).kennung == "3f0c"


def test_andere_anmeldedienste_brauchen_nur_eine_andere_einstellung(dienst: Dienst) -> None:
    wie_entra = oidc.verfahren(
        einstellung(
            dienst,
            ROLLENFELD="roles",
            KENNUNGSFELD="tid, oid",
            TOKENAUSSTELLER="https://sts.example.com/labor/",
        )
    )
    person = wie_entra.pruefe(
        token(
            felder(
                dienst,
                iss="https://sts.example.com/labor/",
                tid="t1",
                oid="o1",
                roles=["labor-lesen"],
            )
        )
    )
    assert (person.kennung, person.rollen) == ("t1/o1", frozenset({"lesen"}))

    # AD FS schickt bei einer einzigen Gruppe einen Text statt einer Liste
    eine = oidc.verfahren(einstellung(dienst)).pruefe(token(felder(dienst, groups="labor-lesen")))
    assert eine.rollen == {"lesen"}


def test_ohne_anmeldedienst_ist_es_ein_ausfall_und_keine_abmeldung(dienst: Dienst) -> None:
    tot = einstellung(dienst, SCHLUESSEL="http://127.0.0.1:9/schluessel")
    api = TestClient(anwendung(None, None, "", oidc.verfahren(tot)))  # type: ignore[arg-type]

    antwort = api.get("/api/ich", headers={"Authorization": f"Bearer {token(felder(dienst))}"})

    assert (antwort.status_code, antwort.json()["detail"]) == (
        503,
        "Der Anmeldedienst antwortet nicht",
    )


def test_erfundene_schluessel_loesen_keine_flut_von_anfragen_aus(dienst: Dienst) -> None:
    pruefe = oidc.verfahren(einstellung(dienst)).pruefe
    pruefe(token(felder(dienst)))
    for nr in range(20):
        with pytest.raises(NichtAngemeldet):
            pruefe(token(felder(dienst), kid=f"erfunden-{nr}"))

    assert dienst.anfragen.count("/schluessel") == 1


@pytest.mark.parametrize(
    ("falsch", "meldung"),
    [
        ({"AUSSTELLER": "http://anmeldung.example.com"}, "AUSSTELLER braucht https"),
        (
            {
                "AUSSTELLER": "https://anmeldung.example.com",
                "SCHLUESSEL": "http://anmeldung.intern/schluessel",
            },
            "SCHLUESSEL braucht https",
        ),
        ({"ZUORDNUNG": '{"labor-lesen": "chefin"}'}, "ZUORDNUNG"),
        ({"ZUORDNUNG": "{}"}, "ZUORDNUNG"),
        ({"ZUORDNUNG": "labor"}, "kein JSON"),
        ({"EMPFAENGER": ""}, "EMPFAENGER ist nicht gesetzt"),
    ],
)
def test_mit_falscher_einstellung_startet_die_schnittstelle_nicht(
    dienst: Dienst, falsch: dict[str, str], meldung: str
) -> None:
    with pytest.raises(SystemExit, match=meldung):
        einstellung(dienst, **falsch)


def test_die_schluessel_kommen_nur_zum_ausprobieren_ohne_https(dienst: Dienst) -> None:
    """In den Containern liegt der Anmeldedienst unter localhost, die Schlüssel im Netz daneben."""
    im_netz = "http://anmeldedienst:8080/schluessel"

    assert einstellung(dienst, SCHLUESSEL=im_netz).schluessel == im_netz
    betrieb = einstellung(
        dienst,
        AUSSTELLER="https://anmeldung.example.com",
        SCHLUESSEL="https://anmeldung.example.com/schluessel",
    )
    assert betrieb.schluessel == "https://anmeldung.example.com/schluessel"
