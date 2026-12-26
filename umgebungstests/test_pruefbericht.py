"""Der Prüfbericht vom fertigen Dauerlauf bis zum freigegebenen PDF, mit echtem LuaLaTeX."""

import hashlib
import io
import json
from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import dagster as dg
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select
from umgebungstests.conftest import ENDPUNKT, GEHEIMNIS, ZUGANG
from umgebungstests.hilfen import Hochladen, pruefe_pdfa

from pruefdaten_datenbank.modelle import Pruefbericht
from pruefdaten_datenbank.verbindung import Sitzungen, adresse_von
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import schluessel_pruefbericht
from pruefdaten_plattform.freigabe import gib_frei as gib_vorschrift_frei
from pruefdaten_plattform.nachrechnen import veraltete
from pruefdaten_plattform.pflege import GrenzWerte, pflege_versuch, setze_grenze
from pruefdaten_plattform.pruefbericht import faellig
from pruefdaten_plattform.pruefbericht.ablage import (
    DatenFehlen,
    NichtFreizugeben,
    erstelle,
    gib_frei,
)
from pruefdaten_plattform.pruefbericht.daten import NichtsZuBerichten, sammle
from pruefdaten_plattform.pruefbericht.faellig import faellige
from pruefdaten_plattform.pruefbericht.setzen import Angaben, SatzFehler
from pruefdaten_plattform.verarbeiten import verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus
from pruefdaten_steuerung.definitionen import (
    Plattform,
    faellige_pruefberichte,
    pruefberichte,
)

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

P1 = dauerlaeufe(gesamt=3)[0]
PERSONEN = {
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"}), "k-paul"),
    "kennwort-fach-00000000": Person(
        "Frieda", frozenset({"lesen", "fachverantwortung"}), "k-frieda"
    ),
}
PAUL, FRIEDA = ({"Authorization": f"Bearer {k}"} for k in PERSONEN)


def ohne_satz(tex: str, angaben: Angaben, anhang: Mapping[str, bytes]) -> bytes:
    """Statt LuaLaTeX, wo es nicht um das PDF geht."""
    kopf = f"{angaben.nummer} {angaben.freigegeben_von} {sorted(anhang)}"
    return f"{kopf}\n{tex}".encode()


@pytest.fixture
def liefere(zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path) -> Any:
    def liefern(nr: int, variante: int = 0) -> int:
        ziel = f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr, variante)), ziel)
        nummer = verbuche(zugriff, ziel).datei_id
        assert nummer is not None
        verarbeite(zugriff, nummer)
        return nummer

    return liefern


@pytest.fixture
def lauf(sitzungen: Sitzungen, liefere: Any) -> int:
    """Ein fertiger Dauerlauf mit drei Lastzyklen. Gibt die Nummer des Versuchs zurück."""
    for nr in (1, 2, 3):
        liefere(nr)
    gib_vorschrift_frei(sitzungen, VERSION, "Fachverantwortung")
    return 1


def eintraege(sitzungen: Sitzungen) -> list[Pruefbericht]:
    with sitzungen() as sitzung:
        return list(sitzung.scalars(select(Pruefbericht).order_by(Pruefbericht.nummer)))


def test_ohne_freigegebene_kennwerte_gibt_es_nichts_zu_berichten(
    zugriff: Zugriff, liefere: Any
) -> None:
    liefere(1)

    with pytest.raises(NichtsZuBerichten):
        erstelle(zugriff, 1, "Paul", setze=ohne_satz)
    with pytest.raises(LookupError):
        erstelle(zugriff, 999, "Paul", setze=ohne_satz)
    assert eintraege(zugriff.sitzungen) == []


def test_steuerung_setzt_den_entwurf_und_die_freigabe_steht_im_pdf(
    zugriff: Zugriff, bucket: str, lauf: int
) -> None:
    adresse = adresse_von(zugriff.sitzungen)
    plattform = Plattform(
        datenbank=adresse, endpunkt=ENDPUNKT, bucket=bucket, zugang=ZUGANG, geheimnis=GEHEIMNIS
    )

    def anforderungen() -> list[dg.RunRequest]:
        with dg.DagsterInstance.ephemeral() as leer:
            ergebnis = faellige_pruefberichte(
                dg.build_sensor_context(leer, resources={"plattform": plattform})
            )
        return ergebnis if isinstance(ergebnis, list) else []

    (a,) = anforderungen()
    assert pruefberichte.execute_in_process(
        run_config=a.run_config, resources={"plattform": plattform}
    ).success
    assert anforderungen() == []

    api = TestClient(anwendung(zugriff, bucket, lokal.verfahren(PERSONEN)))
    offen = api.get(f"/api/versuche/{lauf}/pruefberichte", headers=PAUL).json()
    (entwurf,) = offen["berichte"]
    assert (entwurf["stand"], entwurf["erstellt_von"]) == ("entwurf", "steuerung")
    assert (offen["fertig"], offen["neu_sinnvoll"], offen["fehlend"]) == (True, False, "")
    meldungen = api.get("/api/stand", headers=PAUL).json()["meldungen"]
    assert [m["zustaendig"] for m in meldungen if m["art"] == "pruefbericht"] == [
        "fachverantwortung"
    ]
    pdf = api.get(f"/api/pruefberichte/{entwurf['id']}/pdf", headers=PAUL)
    assert pdf.content.startswith(b"%PDF-")
    assert "P1-V001-1-entwurf.pdf" in pdf.headers["content-disposition"]

    weg = f"/api/pruefberichte/{entwurf['id']}/freigabe"
    assert api.post(weg, headers=PAUL, json={}).status_code == 403
    frei = api.post(weg, headers=FRIEDA, json={"bemerkung": "100 % in Ordnung"})
    assert frei.status_code == 200, frei.text
    (bericht,) = frei.json()["berichte"]
    assert (bericht["stand"], bericht["freigegeben_von"]) == ("freigegeben", "Frieda")
    endgueltig = api.get(f"/api/pruefberichte/{entwurf['id']}/pdf", headers=PAUL).content
    assert endgueltig.startswith(b"%PDF-")
    assert endgueltig != pdf.content
    assert hashlib.sha256(endgueltig).hexdigest() == bericht["sha256"]
    assert api.post(weg, headers=FRIEDA, json={}).status_code == 409


def test_seiten_liegen_quer_und_tragen_namen(zugriff: Zugriff, liefere: Any, lauf: int) -> None:
    # Strenge Grenze: Alle Lastzyklen liegen ausserhalb und bekommen ihre eigene Seite
    streng = GrenzWerte(r2_mindestens=0.99999, abweichung_hoechstens=0.5)
    setze_grenze(zugriff.sitzungen, lauf, "kraft", "Frieda", streng)
    erstelle(zugriff, lauf, "Paul")

    pdf = PdfReader(
        io.BytesIO(zugriff.speicher.lies(schluessel_pruefbericht(lauf, 1, "entwurf.pdf")) or b"")
    )

    namen = [
        "Deckblatt",
        "Ergebnis und Inhalt",
        "Regelgüte Kraft: R²",
        "Regelgüte Kraft: grösste Abweichung",
        "Regelgüte Kraft: ausserhalb der Grenzen",
        "Verlauf: Steifigkeit",
        "Verlauf: Arbeit je Lastzyklus",
        "Verlauf: Mittlere Temperatur",
        "Kollektiv Kraft Ist",
        "Kollektiv Kraft Ist: Tabelle",
        "Herkunft der Daten",
    ]
    assert pdf.page_labels == namen
    assert [
        (e.title, pdf.get_destination_page_number(e))
        for e in pdf.outline
        if not isinstance(e, list)
    ] == [(name, seite) for seite, name in enumerate(namen)]
    ziel = pdf.named_destinations["regelguete-kraft-r2"]
    assert pdf.get_destination_page_number(ziel) == 2
    assert all(s.mediabox.width > s.mediabox.height for s in pdf.pages)
    assert pdf.metadata is not None
    assert pdf.metadata.title == "Prüfbericht P1-V001, Fassung 1 (Entwurf)"


def test_boeswillige_angaben_lassen_sich_setzen_und_der_anhang_steckt_im_pdf(
    zugriff: Zugriff, lauf: int, tmp_path: Path
) -> None:
    pflege_versuch(
        zugriff.sitzungen, lauf, "Paul", {"pruefling": r'\input{/etc/passwd} "%$#_^~{" 東'}
    )

    entwurf = erstelle(zugriff, lauf, r"Paul \end{document} <&>")
    gib_frei(zugriff, entwurf.id, "Frieda", "100 % <in> Ordnung")

    for name in ("entwurf.pdf", "bericht.pdf"):
        inhalt = zugriff.speicher.lies(schluessel_pruefbericht(lauf, 1, name)) or b""
        (tmp_path / name).write_bytes(inhalt)
        im_pdf = {k: v[0] for k, v in PdfReader(io.BytesIO(inhalt)).attachments.items()}
        assert sorted(im_pdf) == [
            "kennwerte.csv",
            "kollektiv.csv",
            "lastzyklen.csv",
            "regelguete.csv",
        ]
        for datei, csv in im_pdf.items():
            assert csv == zugriff.speicher.lies(schluessel_pruefbericht(lauf, 1, datei))
    zeilen = im_pdf["lastzyklen.csv"].decode("utf-8-sig").splitlines()
    assert [z.split(";")[:4] for z in zeilen] == [
        ["Lastzyklus", "Messdatei", "Fassung", "Rechenvorschrift"],
        *([str(n), f"P1-V001_{n:04d}.tdms", "1", VERSION] for n in (1, 2, 3)),
    ]
    pruefe_pdfa(tmp_path)


def test_neue_fassung_nur_wenn_sich_etwas_geaendert_hat(
    zugriff: Zugriff, liefere: Any, lauf: int
) -> None:
    erste = erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    nochmals = erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    assert (erste.neu, nochmals.neu, nochmals.id) == (True, False, erste.id)
    gib_frei(zugriff, erste.id, "Frieda", setze=ohne_satz)
    freigegeben = zugriff.speicher.lies(schluessel_pruefbericht(lauf, 1, "bericht.pdf"))

    liefere(2, variante=1)  # Nachlieferung
    (f,) = faellige(zugriff.sitzungen)
    assert (f.versuch_id, f.nummer) == (lauf, 2)
    zweite = erstelle(zugriff, lauf, "steuerung", setze=ohne_satz)

    assert (zweite.nummer, faellige(zugriff.sitzungen)) == (2, [])
    assert [(b.nummer, b.freigegeben_von) for b in eintraege(zugriff.sitzungen)] == [
        (1, "Frieda"),
        (2, None),
    ]
    # Die freigegebene Fassung bleibt, wie sie war
    assert zugriff.speicher.lies(schluessel_pruefbericht(lauf, 1, "bericht.pdf")) == freigegeben
    daten = json.loads(zugriff.speicher.lies(schluessel_pruefbericht(lauf, 2, "daten.json")) or b"")
    assert daten["nachgeliefert"] == [[2, 2]]
    vergleich = daten["aenderungen"]
    assert (vergleich["nummer"], vergleich["werte_gleich"]) == (1, False)
    assert {"was": "Nachgelieferte Lastzyklen", "vorher": "–", "jetzt": "2 (Fassung 2)"} in (
        vergleich["angaben"]
    )
    assert {(r["geaendert"], r["lastzyklus"]) for r in vergleich["reihen"]} == {(1, 2)}


def test_die_vorauswahl_uebersieht_keine_aenderung(
    zugriff: Zugriff, liefere: Any, lauf: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sie spart das genaue Prüfen. Was einen neuen Bericht verlangt, muss sie trotzdem nennen."""
    monkeypatch.setattr(faellig, "SPIELRAUM", timedelta(0))
    sitzungen = zugriff.sitzungen
    neu = "99.0.0"

    def neue_version() -> None:
        gib_vorschrift_frei(sitzungen, neu, "Frieda")
        verarbeite_alle(zugriff, veraltete(sitzungen, neu), version=neu)

    aenderungen: list[Callable[[], object]] = [
        lambda: None,  # der erste Bericht
        lambda: liefere(2, variante=1),
        lambda: pflege_versuch(sitzungen, lauf, "Paul", {"auftrag": "A-9"}),
        lambda: setze_grenze(sitzungen, lauf, "kraft", "Paul", GrenzWerte(0.9, 0.2)),
        lambda: setze_grenze(sitzungen, lauf, "kraft", "Paul", None),
        neue_version,
    ]
    for nummer, aendere in enumerate(aenderungen, 1):
        aendere()
        assert [f.nummer for f in faellige(sitzungen)] == [nummer]
        erstelle(zugriff, lauf, "steuerung", setze=ohne_satz)
        with sitzungen() as sitzung:
            assert faellig.kandidaten(sitzung) == []


def test_neue_rechenvorschrift_verlangt_eine_neue_freigabe_und_nennt_die_aenderungen(
    zugriff: Zugriff, lauf: int
) -> None:
    erste = erstelle(zugriff, lauf, "steuerung", setze=ohne_satz)
    gib_frei(zugriff, erste.id, "Frieda", setze=ohne_satz)
    neu = "99.0.0"
    gib_vorschrift_frei(zugriff.sitzungen, neu, "Frieda")
    dateien = veraltete(zugriff.sitzungen, neu)

    # Erst wenn alle Lastzyklen nachgerechnet sind, entsteht ein neuer Entwurf
    verarbeite_alle(zugriff, dateien[:2], version=neu)
    assert faellige(zugriff.sitzungen) == []
    verarbeite_alle(zugriff, dateien[2:], version=neu)
    assert [f.nummer for f in faellige(zugriff.sitzungen)] == [2]
    erstelle(zugriff, lauf, "steuerung")

    assert [b.freigegeben_von for b in eintraege(zugriff.sitzungen)] == ["Frieda", None]
    daten = json.loads(zugriff.speicher.lies(schluessel_pruefbericht(lauf, 2, "daten.json")) or b"")
    vergleich = daten["aenderungen"]
    assert vergleich["angaben"] == [{"was": "Rechenvorschrift", "vorher": VERSION, "jetzt": neu}]
    assert vergleich["werte_gleich"]
    pdf = PdfReader(
        io.BytesIO(zugriff.speicher.lies(schluessel_pruefbericht(lauf, 2, "entwurf.pdf")) or b"")
    )
    assert pdf.page_labels[2] == "Änderungen seit Fassung 1"
    assert "Alle Werte sind gleich geblieben." in pdf.pages[2].extract_text()


def test_ohne_die_daten_der_freigegebenen_fassung_entsteht_keine_neue(
    zugriff: Zugriff, s3: S3Client, bucket: str, lauf: int
) -> None:
    erste = erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    gib_frei(zugriff, erste.id, "Frieda", setze=ohne_satz)
    pflege_versuch(zugriff.sitzungen, lauf, "Paul", {"auftrag": "A-neu"})
    s3.delete_object(Bucket=bucket, Key=schluessel_pruefbericht(lauf, 1, "daten.json"))

    with pytest.raises(DatenFehlen):
        erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    assert len(eintraege(zugriff.sitzungen)) == 1


def test_ein_ueberholter_entwurf_laesst_sich_nicht_freigeben(zugriff: Zugriff, lauf: int) -> None:
    alt = erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    pflege_versuch(zugriff.sitzungen, lauf, "Paul", {"auftrag": "A-neu"})

    with pytest.raises(NichtFreizugeben, match="geändert"):
        gib_frei(zugriff, alt.id, "Frieda", setze=ohne_satz)
    neu = erstelle(zugriff, lauf, "Paul", setze=ohne_satz)
    with pytest.raises(NichtFreizugeben, match="schon Fassung 2"):
        gib_frei(zugriff, alt.id, "Frieda", setze=ohne_satz)
    gib_frei(zugriff, neu.id, "Frieda", setze=ohne_satz)


def test_scheitert_der_satz_entsteht_keine_fassung(zugriff: Zugriff, lauf: int) -> None:
    def kaputt(tex: str, angaben: Angaben, anhang: Mapping[str, bytes]) -> bytes:
        raise SatzFehler("kaputt")

    with pytest.raises(SatzFehler):
        erstelle(zugriff, lauf, "Paul", setze=kaputt)

    assert eintraege(zugriff.sitzungen) == []
    assert zugriff.speicher.schluessel("pruefberichte/") == set()


def test_eigene_grenzen_und_fehlende_lastzyklen_stehen_in_den_daten(
    sitzungen: Sitzungen, liefere: Any
) -> None:
    liefere(1)
    liefere(3)
    gib_vorschrift_frei(sitzungen, VERSION, "Fachverantwortung")
    streng = GrenzWerte(r2_mindestens=0.99999, abweichung_hoechstens=0.5)
    setze_grenze(sitzungen, 1, "kraft", "Frieda", streng)

    daten = sammle(sitzungen, 1)

    assert (daten.ausgewertet, daten.fehlend) == (2, "2")
    (kraft,) = daten.regelguete
    assert (kraft.grenze.r2_mindestens, kraft.grenze.eigen) == (0.99999, True)
    assert [(p.lastzyklus, p.r2_verletzt, p.abweichung_verletzt) for p in kraft.ausserhalb] == [
        (1, True, False),
        (3, True, False),
    ]
    assert faellige(sitzungen) == []
