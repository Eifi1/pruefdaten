"""Der Vergleich mehrerer Dauerläufe, über die Schnittstelle und mit echtem LuaLaTeX."""

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import func, select
from umgebungstests.hilfen import Hochladen, Sitzungen, pruefe_pdfa

from pruefdaten_datenbank.modelle import Pruefbericht, Versuch
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei as gib_vorschrift_frei
from pruefdaten_plattform.pflege import GrenzWerte, pflege_versuch, setze_grenze
from pruefdaten_plattform.pruefbericht.ablage import erstelle, gib_frei
from pruefdaten_plattform.pruefbericht.laufvergleich import sammle_laeufe
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import verarbeite
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

P1, P2, *_ = dauerlaeufe(gesamt=3)
LEA = {"Authorization": "Bearer kennwort-lesen-0000000"}
PERSONEN = {"kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"}), "k-lea")}
WEG = "/api/vergleich/pdf"


@pytest.fixture
def laeufe(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> tuple[int, int]:
    """P1-V001 mit drei Lastzyklen und P2-V001 mit zweien, die Kennwerte nicht freigegeben."""
    for lauf, bis in ((P1, 3), (P2, 2)):
        for nr in range(1, bis + 1):
            datei = schreibe_lastzyklus(lauf, nr, tmp_path, zufall(1, lauf, nr))
            ziel = f"rohdaten/{lauf.pruefstand}/2026/03/04/{datei.name}"
            lade_hoch(datei, ziel)
            nummer = verbuche(sitzungen, speicher, ziel).datei_id
            assert nummer is not None
            verarbeite(sitzungen, speicher, nummer)
    with sitzungen() as sitzung:
        je_name = {v.name: v.id for v in sitzung.scalars(select(Versuch))}
    return je_name["P1-V001"], je_name["P2-V001"]


def test_vergleich_als_pdf_mit_benannten_seiten_und_csv_aller_laeufe(
    sitzungen: Sitzungen,
    speicher: S3Speicher,
    bucket: str,
    laeufe: tuple[int, int],
    tmp_path: Path,
) -> None:
    eins, zwei = laeufe
    api = TestClient(anwendung(sitzungen, speicher, bucket, lokal.verfahren(PERSONEN)))
    vorher = api.get(WEG, headers=LEA, params={"versuch_id": [eins, zwei]})
    assert (vorher.status_code, vorher.json()["detail"]) == (
        409,
        "Zu P1-V001 gibt es noch keine freigegebenen Kennwerte",
    )
    assert [v["vergleichbar"] for v in api.get("/api/versuche", headers=LEA).json()] == [False] * 2
    gib_vorschrift_frei(sitzungen, VERSION, "Frieda")
    assert [v["vergleichbar"] for v in api.get("/api/versuche", headers=LEA).json()] == [True] * 2
    # Böswilliger Text und verschiedene Grenzen müssen sich setzen lassen
    pflege_versuch(sitzungen, zwei, "Paul", {"pruefling": r'\input{/etc/passwd} "%$#_^~{" 東'})
    streng = GrenzWerte(r2_mindestens=0.99999, abweichung_hoechstens=0.5)
    setze_grenze(sitzungen, zwei, "kraft", "Frieda", streng)

    # P2 zuerst genannt: P2 ist der Bezug
    antwort = api.get(WEG, headers=LEA, params={"versuch_id": [zwei, eins]})

    assert antwort.status_code == 200, antwort.text
    assert "vergleich-P2-V001-P1-V001.pdf" in antwort.headers["content-disposition"]
    pdf = PdfReader(io.BytesIO(antwort.content))
    assert pdf.page_labels == [
        "Deckblatt",
        "Vergleichbarkeit und Inhalt",
        "Kennwerte im Vergleich",
        "Regelgüte Kraft: R²",
        "Regelgüte Kraft: grösste Abweichung",
        "Verlauf: Steifigkeit",
        "Verlauf: Arbeit je Lastzyklus",
        "Verlauf: Mittlere Temperatur",
        "Kollektiv Kraft Ist",
        "Herkunft der Daten",
    ]
    assert pdf.metadata is not None
    assert (pdf.metadata.title, pdf.metadata.author) == ("Vergleich P2-V001, P1-V001", "Lea")
    assert all("Auswertung, nicht freigegeben" in s.extract_text() for s in pdf.pages)
    assert "Verschiedene Grenzen der Regelgüte Kraft" in pdf.pages[1].extract_text()
    assert "Steifigkeit (Lastzyklus 2)" in pdf.pages[2].extract_text()
    zeilen = list(
        csv.reader(
            io.StringIO(pdf.attachments["lastzyklen.csv"][0].decode("utf-8-sig")), delimiter=";"
        )
    )
    assert [z[:2] for z in zeilen] == [
        ["Versuch", "Lastzyklus"],
        ["P2-V001", "1"],
        ["P2-V001", "2"],
        *(["P1-V001", str(n)] for n in (1, 2, 3)),
    ]
    # Es entsteht nichts, was jemand für einen Prüfbericht halten könnte
    assert speicher.schluessel("pruefberichte/") == set()
    with sitzungen() as sitzung:
        assert sitzung.scalar(select(func.count()).select_from(Pruefbericht)) == 0
    ablage = tmp_path / "pdf"
    ablage.mkdir()
    (ablage / "vergleich.pdf").write_bytes(antwort.content)
    pruefe_pdfa(ablage)


def test_unpassende_auswahl_wird_abgelehnt(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, laeufe: tuple[int, int]
) -> None:
    gib_vorschrift_frei(sitzungen, VERSION, "Frieda")
    eins, _ = laeufe
    api = TestClient(anwendung(sitzungen, speicher, bucket, lokal.verfahren(PERSONEN)))

    def status(*versuche: int) -> int:
        return api.get(WEG, headers=LEA, params={"versuch_id": list(versuche)}).status_code

    assert [status(eins), status(eins, eins), status(*range(1, 8))] == [422, 422, 422]
    assert status(eins, 999) == 404
    assert api.get(WEG, params={"versuch_id": list(laeufe)}).status_code == 401


def test_das_deckblatt_sagt_ob_ein_pruefbericht_freigegeben_ist(
    sitzungen: Sitzungen, speicher: S3Speicher, laeufe: tuple[int, int]
) -> None:
    gib_vorschrift_frei(sitzungen, VERSION, "Frieda")
    eins, _ = laeufe

    def stand() -> list[str]:
        return [lauf.pruefbericht for lauf in sammle_laeufe(sitzungen, laeufe)]

    entwurf = erstelle(sitzungen, speicher, eins, "Paul", setze=lambda *_: b"%PDF")
    assert stand() == ["nicht freigegeben"] * 2
    gib_frei(sitzungen, speicher, entwurf.id, "Frieda", setze=lambda *_: b"%PDF")
    assert stand() == ["Fassung 1 freigegeben", "nicht freigegeben"]
    pflege_versuch(sitzungen, eins, "Paul", {"auftrag": "A-neu"})
    assert stand()[0] == "Fassung 1 freigegeben, Daten seither geändert"
