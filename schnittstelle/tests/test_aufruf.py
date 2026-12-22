from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import pruefdaten_schnittstelle
from pruefdaten_schnittstelle import entwicklung
from pruefdaten_schnittstelle.aufruf import aus_der_umgebung, eigene_ordner


def test_ohne_personen_startet_die_schnittstelle_nicht(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCHNITTSTELLE_ZUGAENGE", raising=False)

    with pytest.raises(SystemExit, match="SCHNITTSTELLE_ZUGAENGE"):
        aus_der_umgebung()


def test_beim_neuladen_werden_die_eigenen_pakete_beobachtet() -> None:
    ordner = eigene_ordner()

    assert str(Path(pruefdaten_schnittstelle.__file__).parent) in ordner
    assert all(Path(o).name.startswith("pruefdaten_") for o in ordner)


ZUGAENGE = '{"kennwort-pruefen-00000": {"name": "Paul", "rollen": ["pruefen"]}}'
WEG = "/api/entwicklung/personen"


@pytest.fixture
def umgebung(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("SCHNITTSTELLE_ZUGAENGE", ZUGAENGE)
    monkeypatch.setenv("PRUEFDATEN_DB", "postgresql+psycopg://x:y@localhost:5432/z")
    for name in ("SPEICHER_ENDPUNKT", "SPEICHER_ZUGANG", "SPEICHER_GEHEIMNIS"):
        monkeypatch.setenv(name, "http://localhost:1")
    monkeypatch.delenv(entwicklung.EINSTELLUNG, raising=False)
    return monkeypatch


def test_der_personenwechsel_gibt_zugaenge_nur_mit_der_einstellung_heraus(
    umgebung: pytest.MonkeyPatch,
) -> None:
    assert TestClient(aus_der_umgebung()).get(WEG).status_code == 404

    umgebung.setenv(entwicklung.EINSTELLUNG, "ja")
    api = TestClient(aus_der_umgebung())

    (paul,) = api.get(WEG).json()
    assert (paul["name"], paul["rollen"]) == ("Paul", ["lesen", "pruefen"])
    kopf = {"Authorization": f"Bearer {paul['kennwort']}"}
    assert api.get("/api/ich", headers=kopf).json()["name"] == "Paul"
    assert WEG not in api.get("/openapi.json").json()["paths"]


@pytest.mark.parametrize("rechner", ["datenbank", "10.0.0.5", "localhost.example.com"])
def test_mit_einer_fremden_datenbank_startet_der_personenwechsel_nicht(
    umgebung: pytest.MonkeyPatch, rechner: str
) -> None:
    umgebung.setenv(entwicklung.EINSTELLUNG, "ja")
    umgebung.setenv("PRUEFDATEN_DB", f"postgresql+psycopg://x:y@{rechner}:5432/z")

    with pytest.raises(SystemExit, match="auf diesem Rechner"):
        aus_der_umgebung()
