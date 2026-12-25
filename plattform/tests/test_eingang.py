"""Der Eingang versteht die Meldungen des Speichers und stösst nur für Messdateien an."""

from typing import Any

from fastapi.testclient import TestClient

from pruefdaten_plattform import pruefstand_aus, schluessel_vorschau
from pruefdaten_plattform.eingang import anwendung, schluessel_aus


def meldung(schluessel: str, bucket: str = "pruefdaten") -> dict[str, Any]:
    """Wie RustFS sie schickt, gekürzt auf das, was der Eingang liest."""
    return {
        "EventName": "s3:ObjectCreated:Put",
        "Key": f"{bucket}/{schluessel}",
        "Records": [
            {
                "eventName": "s3:ObjectCreated:Put",
                "s3": {
                    "bucket": {"name": bucket, "arn": f"arn:aws:s3:::{bucket}"},
                    "object": {"key": schluessel, "size": 1},
                },
            }
        ],
    }


def test_der_schluessel_kommt_kodiert() -> None:
    kodiert = "rohdaten%2FP1%2F2026%2F12%2F12%2FLauf+2+%28neu%29.tdms"

    assert schluessel_aus(meldung(kodiert), "pruefdaten") == [
        "rohdaten/P1/2026/12/12/Lauf 2 (neu).tdms"
    ]


def test_nur_messdateien_des_eigenen_buckets() -> None:
    assert schluessel_aus(meldung("rohdaten%2FP1%2Fx.tdms", bucket="anderer"), "pruefdaten") == []
    assert schluessel_aus(meldung("lebenszeichen%2FP1.json"), "pruefdaten") == []
    assert schluessel_aus(meldung("quittung%2Frohdaten%2FP1%2Fx.tdms"), "pruefdaten") == []


def test_unverstaendliche_meldung_stoesst_nichts_an() -> None:
    assert schluessel_aus({}, "pruefdaten") == []
    assert schluessel_aus({"Records": None}, "pruefdaten") == []
    assert schluessel_aus({"Records": [{"s3": {"bucket": {}}}, "Unsinn"]}, "pruefdaten") == []


def test_meldung_stoesst_das_verbuchen_an() -> None:
    verbucht: list[str] = []
    eingang = TestClient(anwendung("pruefdaten", verbucht.append))

    antwort = eingang.post("/ereignis", json=meldung("rohdaten%2FP1%2F2026%2F12%2F12%2Fa.tdms"))

    assert antwort.status_code == 200
    assert verbucht == ["rohdaten/P1/2026/12/12/a.tdms"]
    assert antwort.json() == {"verbucht": verbucht, "berichte": []}


def test_ein_bericht_des_uebergabedienstes_wird_verbucht() -> None:
    verbucht: list[str] = []
    berichte: list[str] = []
    eingang = TestClient(anwendung("pruefdaten", verbucht.append, berichte.append))

    antwort = eingang.post(
        "/ereignis", json=meldung("berichte%2FP1%2F2026%2F12%2F19%2F100000000000.json")
    )

    assert antwort.json() == {
        "verbucht": [],
        "berichte": ["berichte/P1/2026/12/19/100000000000.json"],
    }
    assert (verbucht, berichte) == ([], ["berichte/P1/2026/12/19/100000000000.json"])


def test_scheitert_das_verbuchen_erfaehrt_es_der_speicher() -> None:
    """Auf einen Fehler hin stellt der Speicher die Meldung noch einmal zu."""

    def verbuche(schluessel: str) -> None:
        raise ConnectionError("Datenbank nicht erreichbar")

    eingang = TestClient(anwendung("pruefdaten", verbuche), raise_server_exceptions=False)

    assert eingang.post("/ereignis", json=meldung("rohdaten%2FP1%2Fa.tdms")).status_code == 500


def test_lebenszeichen() -> None:
    eingang = TestClient(anwendung("pruefdaten", print))

    assert eingang.get("/").status_code == 200
    assert eingang.head("/ereignis").status_code == 200


def test_pruefstand_steht_im_schluessel() -> None:
    assert pruefstand_aus("rohdaten/P1/2026/03/04/P1-V001_0002.tdms") == "P1"
    assert pruefstand_aus("rohdaten/Halle 2 Ost/2026/03/04/lauf.tdms") == "Halle 2 Ost"
    assert pruefstand_aus("rohdaten/P1/lauf.tdms") is None
    assert pruefstand_aus("rohdaten/P1/2026/03/04/unterordner/lauf.tdms") is None
    assert pruefstand_aus("vorschau/rohdaten/P1/2026/03/04/lauf.tdms") is None


def test_vorschau_liegt_neben_keiner_messdatei() -> None:
    """Sonst würde das Ablegen der Vorschau selbst eine Meldung auslösen."""
    vorschau = schluessel_vorschau("rohdaten/P1/2026/03/04/lauf.tdms", 2)

    assert vorschau == "vorschau/rohdaten/P1/2026/03/04/lauf.tdms/2.json"
    assert schluessel_aus(meldung(vorschau), "pruefdaten") == []


def test_ein_lebenszeichen_wird_nur_weitergesagt() -> None:
    verbucht: list[str] = []
    gemeldet: list[str] = []
    eingang = TestClient(anwendung("pruefdaten", verbucht.append, verbucht.append, gemeldet.append))

    eingang.post("/ereignis", json=meldung("lebenszeichen%2FP1.json"))
    eingang.post("/ereignis", json=meldung("meldungen%2FP1%2Fa.tdms.tmp.json"))
    eingang.post("/ereignis", json=meldung("quittung%2Frohdaten%2FP1%2Fx.tdms%2Fab.json"))

    assert (verbucht, gemeldet) == ([], ["lebenszeichen", "meldungen"])
