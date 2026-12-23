from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import pruefdaten_schnittstelle
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.aufruf import aus_der_umgebung, eigene_ordner


def test_beim_neuladen_werden_die_eigenen_pakete_beobachtet() -> None:
    ordner = eigene_ordner()

    assert str(Path(pruefdaten_schnittstelle.__file__).parent) in ordner
    assert all(Path(o).name.startswith("pruefdaten_") for o in ordner)


PAUL = '{"name": "Paul", "kennung": "lokal-paul", "rollen": ["lesen", "pruefen"]}'
ZUGAENGE = f'{{"zugang-pruefen-00000": {PAUL}}}'
OIDC = {
    "SCHNITTSTELLE_OIDC_AUSSTELLER": "https://anmeldung.example.com/realms/labor",
    "SCHNITTSTELLE_OIDC_CLIENT": "oberflaeche",
    "SCHNITTSTELLE_OIDC_EMPFAENGER": "schnittstelle",
    "SCHNITTSTELLE_OIDC_ZUORDNUNG": '{"labor-lesen": "lesen"}',
}


@pytest.fixture
def umgebung(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("PRUEFDATEN_DB", "postgresql+psycopg://x:y@localhost:5432/z")
    for name in ("SPEICHER_ENDPUNKT", "SPEICHER_ZUGANG", "SPEICHER_GEHEIMNIS"):
        monkeypatch.setenv(name, "http://localhost:1")
    for name in (lokal.EINSTELLUNG, lokal.SCHALTER, *OIDC):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


VON_HIER, VON_AUSSEN = ("127.0.0.1", 50000), ("192.0.2.7", 50000)


def test_ohne_eingestellte_anmeldung_startet_die_schnittstelle_nicht(
    umgebung: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(SystemExit, match="Keine Anmeldung eingestellt"):
        aus_der_umgebung()


def test_die_erfundenen_personen_gehen_ohne_anmeldung_an_die_oberflaeche(
    umgebung: pytest.MonkeyPatch,
) -> None:
    umgebung.setenv(lokal.EINSTELLUNG, ZUGAENGE)
    umgebung.setenv(lokal.SCHALTER, "ja")
    api = TestClient(aus_der_umgebung(), client=VON_HIER)

    wie = api.get("/api/anmeldung").json()

    assert (wie["art"], [p["name"] for p in wie["personen"]]) == ("lokal", ["Paul"])
    kopf = {"Authorization": f"Bearer {wie['personen'][0]['zugang']}"}
    assert api.get("/api/ich", headers=kopf).json()["kennung"] == "lokal-paul"


def test_von_einem_anderen_rechner_aus_nennt_die_schnittstelle_keine_zugaenge(
    umgebung: pytest.MonkeyPatch,
) -> None:
    umgebung.setenv(lokal.EINSTELLUNG, ZUGAENGE)
    umgebung.setenv(lokal.SCHALTER, "ja")

    wie = TestClient(aus_der_umgebung(), client=VON_AUSSEN).get("/api/anmeldung").json()

    assert (wie["art"], wie["personen"]) == ("lokal", [])


@pytest.mark.parametrize(
    ("absender", "von_hier"),
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("::ffff:127.0.0.1", True),
        ("192.0.2.7", False),
        ("::ffff:192.0.2.7", False),
        ("testclient", False),
        (None, False),
    ],
)
def test_nur_loopback_gilt_als_dieser_rechner(absender: str | None, von_hier: bool) -> None:
    assert lokal.von_diesem_rechner(absender) is von_hier


@pytest.mark.parametrize("schalter", [None, "", "nein", "true"])
def test_die_zugaenge_allein_schalten_die_erfundenen_personen_nicht_ein(
    umgebung: pytest.MonkeyPatch, schalter: str | None
) -> None:
    """Früher standen in derselben Einstellung Kennwörter: Wer sie übernimmt, legt nichts offen."""
    umgebung.setenv(lokal.EINSTELLUNG, ZUGAENGE)
    if schalter is not None:
        umgebung.setenv(lokal.SCHALTER, schalter)

    with pytest.raises(SystemExit, match="nur in der lokalen Entwicklung"):
        aus_der_umgebung()


@pytest.mark.parametrize("rechner", ["datenbank", "10.0.0.5", "localhost.example.com"])
def test_im_betrieb_lassen_sich_die_erfundenen_personen_nicht_einschalten(
    umgebung: pytest.MonkeyPatch, rechner: str
) -> None:
    umgebung.setenv(lokal.EINSTELLUNG, ZUGAENGE)
    umgebung.setenv(lokal.SCHALTER, "ja")
    umgebung.setenv("PRUEFDATEN_DB", f"postgresql+psycopg://x:y@{rechner}:5432/z")

    with pytest.raises(SystemExit, match="auf diesem Rechner"):
        aus_der_umgebung()


def test_mit_einem_anmeldedienst_gibt_es_keine_erfundenen_personen(
    umgebung: pytest.MonkeyPatch,
) -> None:
    for name, wert in OIDC.items():
        umgebung.setenv(name, wert)

    # Der Anmeldedienst muss beim Start nicht laufen
    wie = TestClient(aus_der_umgebung()).get("/api/anmeldung").json()

    assert (wie["art"], wie["client"], wie["personen"]) == ("oidc", "oberflaeche", [])
    umgebung.setenv(lokal.EINSTELLUNG, ZUGAENGE)
    with pytest.raises(SystemExit, match="nicht beides"):
        aus_der_umgebung()
