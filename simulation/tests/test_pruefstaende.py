"""Die simulierten Prüfstände auf Anstoss, ohne Übergabedienste."""

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from nptdms import TdmsFile

from pruefdaten_simulation import pruefstaende as ps


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(ps, "ORDNER", tmp_path / "messrechner")
    monkeypatch.setattr(ps, "JOURNALE", tmp_path / "journal")
    return TestClient(ps.anwendung(dienst=None))


def stosse_an(api: TestClient, **auftrag: object) -> dict[str, object]:
    antwort = api.post("/simulation/lastzyklus", json={"sekunden": 0, **auftrag})
    assert antwort.status_code == 202, antwort.text
    return dict(antwort.json())


def fertig(api: TestClient, pruefstand: str) -> None:
    """Wartet, bis der Prüfstand nichts mehr schreibt."""
    frist = time.monotonic() + 20
    while time.monotonic() < frist:
        staende = api.get("/simulation/").json()["pruefstaende"]
        if next(p for p in staende if p["name"] == pruefstand)["schreibt"] is None:
            return
        time.sleep(0.05)
    raise AssertionError(f"{pruefstand} schreibt noch")


def test_jeder_pruefstand_mit_seinem_dauerlauf(api: TestClient) -> None:
    staende = {p["name"]: p for p in api.get("/simulation/").json()["pruefstaende"]}

    assert (staende["P1"]["programm"], staende["P1"]["versuch"]) == ("RigControl", "P1-V001")
    assert staende["P1"]["letzter_lastzyklus"] is None
    assert staende["P4"]["stoerfaelle"] == ["fremd"]
    assert "regelabweichung" in staende["P2"]["stoerfaelle"]


def test_lastzyklen_beginnen_jetzt_und_zaehlen_weiter(api: TestClient) -> None:
    assert stosse_an(api, pruefstand="P1", anzahl=2) == {
        "pruefstand": "P1",
        "versuch": "P1-V001",
        "lastzyklen": [1, 2],
    }
    fertig(api, "P1")

    ordner = ps.ORDNER / "P1"
    assert sorted(p.name for p in ordner.iterdir()) == ["P1-V001_0001.tdms", "P1-V001_0002.tdms"]
    start = TdmsFile.read_metadata(ordner / "P1-V001_0002.tdms").properties["Startzeit"]
    assert abs(datetime.fromisoformat(start) - datetime.now(UTC)) < timedelta(minutes=1)
    assert stosse_an(api, pruefstand="P1")["lastzyklen"] == [3]


def test_ein_neuer_dauerlauf_beginnt_bei_eins(api: TestClient) -> None:
    stosse_an(api, pruefstand="P2")
    fertig(api, "P2")

    angestossen = stosse_an(api, pruefstand="P2", neuer_dauerlauf=True)

    assert (angestossen["versuch"], angestossen["lastzyklen"]) == ("P2-V002", [1])
    fertig(api, "P2")
    staende = {p["name"]: p for p in api.get("/simulation/").json()["pruefstaende"]}
    assert (staende["P2"]["versuch"], staende["P2"]["letzter_lastzyklus"]) == ("P2-V002", 1)


def test_nachlieferung_und_doppelt_betreffen_den_letzten_lastzyklus(api: TestClient) -> None:
    stosse_an(api, pruefstand="P3", anzahl=2)
    fertig(api, "P3")
    pfad = ps.ORDNER / "P3" / "P3-V001_0002.tdms"
    vorher = pfad.read_bytes()

    assert stosse_an(api, pruefstand="P3", stoerfall="doppelt")["lastzyklen"] == [2]
    fertig(api, "P3")
    assert pfad.read_bytes() == vorher

    assert stosse_an(api, pruefstand="P3", stoerfall="nachlieferung")["lastzyklen"] == [2]
    fertig(api, "P3")
    assert pfad.read_bytes() != vorher


def test_abbruch_laesst_die_vorlaeufige_datei_liegen(api: TestClient) -> None:
    stosse_an(api, pruefstand="P1", stoerfall="abbruch")
    fertig(api, "P1")

    assert [p.name for p in (ps.ORDNER / "P1").iterdir()] == ["P1-V001_0001.tdms.tmp"]


def test_fremde_dateien_nur_auf_p4(api: TestClient) -> None:
    falsch = api.post("/simulation/lastzyklus", json={"pruefstand": "P1", "stoerfall": "fremd"})
    assert falsch.status_code == 422
    assert api.post("/simulation/lastzyklus", json={"pruefstand": "P4"}).status_code == 422

    assert stosse_an(api, pruefstand="P4", stoerfall="fremd", anzahl=2)["lastzyklen"] == [1, 2]
    fertig(api, "P4")
    assert sorted(p.name for p in (ps.ORDNER / "P4").iterdir()) == [
        "log_0001.tdms",
        "log_0002.tdms",
    ]


def test_nichts_doppelt_ohne_vorigen_lastzyklus(api: TestClient) -> None:
    antwort = api.post("/simulation/lastzyklus", json={"pruefstand": "P1", "stoerfall": "doppelt"})

    assert (antwort.status_code, antwort.json()["detail"]) == (409, "P1 hat noch nichts gemessen")


def test_ein_pruefstand_schreibt_eins_nach_dem_anderen(api: TestClient) -> None:
    stosse_an(api, pruefstand="P1", sekunden=2)

    antwort = api.post("/simulation/lastzyklus", json={"pruefstand": "P1"})

    assert antwort.status_code == 409
    assert antwort.json()["detail"] == "P1 schreibt schon P1-V001_0001.tdms"
    fertig(api, "P1")


def test_ein_dauerlauf_laeuft_bis_zur_geplanten_laenge(api: TestClient) -> None:
    angestossen = stosse_an(
        api,
        pruefstand="P2",
        neuer_dauerlauf=True,
        lastzyklen_geplant=3,
        bis_zum_ende=True,
        pause_s=0,
    )

    assert angestossen["lastzyklen"] == [1, 2, 3]
    fertig(api, "P2")
    ordner = ps.ORDNER / "P2"
    assert len(list(ordner.glob("*.tdms"))) == 3
    staende = {p["name"]: p for p in api.get("/simulation/").json()["pruefstaende"]}
    assert (staende["P2"]["letzter_lastzyklus"], staende["P2"]["lastzyklen_geplant"]) == (3, 3)
    voll = api.post("/simulation/lastzyklus", json={"pruefstand": "P2", "bis_zum_ende": True})
    assert voll.status_code == 409
    assert "hat schon alle 3 Lastzyklen" in voll.json()["detail"]


def test_ein_dauerlauf_haelt_nach_dem_laufenden_lastzyklus_an(api: TestClient) -> None:
    stosse_an(api, pruefstand="P1", bis_zum_ende=True, sekunden=1, pause_s=0)
    laufend = api.get("/simulation/").json()["pruefstaende"][0]
    assert (laufend["laeuft_bis"], laufend["haelt_an"]) == (20, False)

    antwort = api.post("/simulation/anhalten", json={"pruefstand": "P1"})

    assert (antwort.status_code, antwort.json()["haelt_an"]) == (202, True)
    fertig(api, "P1")
    # Der laufende Lastzyklus ist fertig geschrieben, kein weiterer begonnen
    assert [p.name for p in (ps.ORDNER / "P1").iterdir()] == ["P1-V001_0001.tdms"]
    danach = api.get("/simulation/").json()["pruefstaende"][0]
    assert (danach["laeuft_bis"], danach["haelt_an"]) == (None, False)
    assert api.post("/simulation/anhalten", json={"pruefstand": "P1"}).status_code == 409


def test_ein_stoerfall_kann_mitten_im_dauerlauf_beginnen(api: TestClient) -> None:
    stosse_an(api, pruefstand="P3", anzahl=2, stoerfall="kanal-fehlt", stoerfall_ab=2, pause_s=0)
    fertig(api, "P3")

    kanaele = [
        {k.name for g in TdmsFile.read(pfad).groups() for k in g.channels()}
        for pfad in sorted((ps.ORDNER / "P3").glob("*.tdms"))
    ]
    assert len(kanaele[0]) == len(kanaele[1]) + 1
    falsch = api.post(
        "/simulation/lastzyklus",
        json={"pruefstand": "P3", "stoerfall": "doppelt", "stoerfall_ab": 2},
    )
    assert falsch.status_code == 422
