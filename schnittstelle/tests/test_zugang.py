"""Anmeldung und Rollen, ohne Datenbank und Speicher."""

import json

import pytest
from fastapi.testclient import TestClient

from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.aufruf import beschreibung_ohne_umgebung
from pruefdaten_schnittstelle.zugang import Person, personen_aus

PERSONEN = {
    "kennwort-nur-lesen-000": Person("Lea Lesen", frozenset({"lesen"})),
    "kennwort-pruefen-00000": Person("Paul Prüfen", frozenset({"lesen", "pruefen"})),
}


@pytest.fixture
def schnittstelle() -> TestClient:
    """Ohne Datenbank und Speicher: Die Rollen werden geprüft, bevor es beides braucht."""
    return TestClient(anwendung(None, None, "pruefdaten", PERSONEN))  # type: ignore[arg-type]


def als(kennwort: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {kennwort}"}


def test_ohne_anmeldung_gibt_es_nichts(schnittstelle: TestClient) -> None:
    assert schnittstelle.get("/api/ich").status_code == 401
    assert schnittstelle.get("/api/regeln").status_code == 401
    assert schnittstelle.get("/api/ich", headers=als("geraten")).status_code == 401


def test_angemeldete_person_sieht_ihre_rollen(schnittstelle: TestClient) -> None:
    antwort = schnittstelle.get("/api/ich", headers=als("kennwort-pruefen-00000"))

    assert antwort.json() == {"name": "Paul Prüfen", "rollen": ["lesen", "pruefen"]}


@pytest.mark.parametrize(
    ("weg", "rolle"),
    [
        ("/api/dateien/1/anstoss", "pruefen"),
        ("/api/rechenvorschriften/1.0.0/freigabe", "fachverantwortung"),
        ("/api/abgleiche", "verwaltung"),
    ],
)
def test_ausloesen_braucht_die_passende_rolle(
    schnittstelle: TestClient, weg: str, rolle: str
) -> None:
    antwort = schnittstelle.post(weg, json={}, headers=als("kennwort-nur-lesen-000"))

    assert antwort.status_code == 403
    assert antwort.json() == {"detail": f"Dafür braucht es die Rolle «{rolle}»"}


def test_pruefen_darf_nicht_freigeben(schnittstelle: TestClient) -> None:
    antwort = schnittstelle.post(
        "/api/rechenvorschriften/1.0.0/freigabe", json={}, headers=als("kennwort-pruefen-00000")
    )

    assert antwort.status_code == 403


def test_regeln_zeigen_was_installiert_ist(schnittstelle: TestClient) -> None:
    regeln = schnittstelle.get("/api/regeln", headers=als("kennwort-nur-lesen-000")).json()

    assert [p["name"] for p in regeln["messprogramme"]] == ["RigControl", "TestSuite", "DuraLab"]
    rigcontrol = regeln["messprogramme"][0]
    assert {"kanal": "Kraft_Ist_N", "signal": "kraft_ist", "pflicht": True} in rigcontrol["kanaele"]
    assert {"messgroesse": "Kraft", "einheit": "kN", "faktor": 1000.0, "versatz": 0.0} in regeln[
        "umrechnungen"
    ]
    assert regeln["klassierungen"][0]["klassenbreite"] == 1000.0


def test_eingang_braucht_keine_anmeldung(schnittstelle: TestClient) -> None:
    """Der Speicher meldet ohne Kennwort. Eine Meldung ohne Messdatei stösst nichts an."""
    antwort = schnittstelle.post("/ereignis", json={"Records": []}).json()
    assert antwort == {"verbucht": [], "berichte": []}


def test_personen_aus_der_einstellung() -> None:
    personen = personen_aus(
        json.dumps({"ein-langes-kennwort-1": {"name": "Vera", "rollen": ["verwaltung"]}})
    )

    assert personen["ein-langes-kennwort-1"] == Person("Vera", frozenset({"lesen", "verwaltung"}))


def test_einstellung_mit_fehler_wird_abgelehnt() -> None:
    with pytest.raises(ValueError, match="Unbekannte Rolle bei Vera: chefin"):
        personen_aus(json.dumps({"ein-langes-kennwort-1": {"name": "Vera", "rollen": ["chefin"]}}))
    with pytest.raises(ValueError, match="kürzer als 16 Zeichen"):
        personen_aus(json.dumps({"kurz": {"name": "Vera"}}))


def test_beschreibung_nennt_jeden_weg_mit_antwort() -> None:
    wege = beschreibung_ohne_umgebung()["paths"]

    assert "/api/dateien/{datei_id}/kennwerte" in wege
    assert "/api/versuche/{versuch_id}/verlauf" in wege
    for weg, arten in wege.items():
        for art, angaben in arten.items():
            assert "200" in angaben["responses"], f"{art} {weg}"
