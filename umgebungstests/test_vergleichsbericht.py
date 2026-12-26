"""Vergleiche als Bericht: ablegen, freigeben, neue Fassungen, und wer welche bekommen hat."""

import hashlib
import io
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import func, select
from umgebungstests.hilfen import Hochladen, pruefe_pdfa

from pruefdaten_datenbank.modelle import (
    Pruefbericht,
    Rechenvorschrift,
    Vergleich,
    Versuch,
)
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei as gib_vorschrift_frei
from pruefdaten_plattform.handelnd import Handelnd
from pruefdaten_plattform.pflege import pflege_versuch
from pruefdaten_plattform.pruefbericht.ablage import (
    NichtAbzulegen,
    NichtFreizugeben,
    erstelle,
    erstelle_zum_vergleich,
    gib_frei,
    lege_vergleich_ab,
)
from pruefdaten_plattform.pruefbericht.daten import Unpassend
from pruefdaten_plattform.pruefbericht.faellig import faellige
from pruefdaten_plattform.pruefbericht.setzen import SatzFehler
from pruefdaten_plattform.pruefbericht.weitergabe import ausstehende, halte_fest, kunden
from pruefdaten_plattform.regelpflege import gib_frei as gib_regel_frei
from pruefdaten_plattform.regelpflege import schlage_vor
from pruefdaten_plattform.verarbeiten import offene, verarbeite
from pruefdaten_plattform.verbuchen import abgleich, verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus

P1, P2, *_ = dauerlaeufe(gesamt=2)
PERSONEN = {
    "kennwort-lesen-0000000": Person("Lea", frozenset({"lesen"}), "k-lea"),
    "kennwort-pruefen-00000": Person("Paul", frozenset({"lesen", "pruefen"}), "k-paul"),
    "kennwort-fach-00000000": Person(
        "Frieda", frozenset({"lesen", "fachverantwortung"}), "k-frieda"
    ),
}
LEA, PAUL, FRIEDA = ({"Authorization": f"Bearer {k}"} for k in PERSONEN)
KUNDE = "Beispiel Antriebe AG"


def ohne_satz(tex: str, angaben: Any, _: Mapping[str, bytes]) -> bytes:
    return f"{angaben.titel}\n{tex}".encode()


@pytest.fixture
def laeufe(zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path) -> tuple[int, int]:
    """P1-V001 und P2-V001, beide fertig, mit freigegebenem Prüfbericht."""
    for lauf in (P1, P2):
        for nr in (1, 2):
            datei = schreibe_lastzyklus(lauf, nr, tmp_path, zufall(1, lauf, nr))
            ziel = f"rohdaten/{lauf.pruefstand}/2026/03/04/{datei.name}"
            lade_hoch(datei, ziel)
            nummer = verbuche(zugriff, ziel).datei_id
            assert nummer is not None
            verarbeite(zugriff, nummer)
    gib_vorschrift_frei(zugriff.sitzungen, VERSION, "Frieda")
    with zugriff.sitzungen() as sitzung:
        je_name = {v.name: v.id for v in sitzung.scalars(select(Versuch))}
    beide = je_name["P1-V001"], je_name["P2-V001"]
    for versuch in beide:
        berichte_frei(zugriff, versuch)
    return beide


def berichte_frei(zugriff: Zugriff, versuch: int) -> int:
    """Eine neue Fassung des Prüfberichts zu einem Lauf, gleich freigegeben."""
    fassung = erstelle(zugriff, versuch, "Paul", setze=ohne_satz)
    gib_frei(zugriff, fassung.id, "Frieda", setze=ohne_satz)
    return fassung.id


def anzahl(sitzungen: Sitzungen, was: Any) -> int:
    with sitzungen() as sitzung:
        return sitzung.scalar(select(func.count()).select_from(was)) or 0


def test_vom_ablegen_ueber_die_freigabe_zum_kunden(
    zugriff: Zugriff,
    bucket: str,
    laeufe: tuple[int, int],
    tmp_path: Path,
) -> None:
    eins, zwei = laeufe
    api = TestClient(anwendung(zugriff, bucket, lokal.verfahren(PERSONEN)))
    ablegen = {"versuch_ids": [zwei, eins]}
    assert api.post("/api/vergleiche", headers=LEA, json=ablegen).status_code == 403

    antwort = api.post("/api/vergleiche", headers=PAUL, json=ablegen)

    assert antwort.status_code == 200, antwort.text
    nummer = antwort.json()["id"]
    assert antwort.json()["neu"] is True
    (vergleich,) = api.get("/api/vergleiche", headers=LEA).json()
    assert (vergleich["kennung"], vergleich["stand"], vergleich["fassung"]) == (
        "VB-0001",
        "entwurf",
        1,
    )
    assert [lauf["name"] for lauf in vergleich["laeufe"]] == ["P2-V001", "P1-V001"]
    weg = f"/api/vergleiche/{nummer}/pruefberichte"
    (entwurf,) = api.get(weg, headers=LEA).json()["berichte"]
    pdf_weg = f"/api/pruefberichte/{entwurf['id']}/pdf"
    pdf = api.get(pdf_weg, headers=LEA)
    assert "vergleichsbericht-VB-0001-1-entwurf.pdf" in pdf.headers["content-disposition"]
    assert (
        "Entwurf, nicht freigegeben" in PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text()
    )

    def meldungen(art: str) -> list[tuple[str, str]]:
        alle = api.get("/api/stand", headers=LEA).json()["meldungen"]
        return [(m["zustaendig"], m["text"]) for m in alle if m["art"] == art]

    assert meldungen("vergleichsbericht") == [
        ("fachverantwortung", "VB-0001: Vergleichsbericht, Fassung 1 wartet auf die Freigabe")
    ]
    an_kunden = f"/api/pruefberichte/{entwurf['id']}/weitergaben"
    assert api.post(an_kunden, headers=PAUL, json={"empfaenger": KUNDE}).status_code == 409
    frei = api.post(
        f"/api/pruefberichte/{entwurf['id']}/freigabe",
        headers=FRIEDA,
        json={"bemerkung": r"100 % \input{/etc/passwd}"},
    )
    assert frei.status_code == 200, frei.text
    assert meldungen("vergleichsbericht") == []

    endgueltig = api.get(pdf_weg, headers=LEA).content
    assert frei.json()["berichte"][0]["sha256"] == hashlib.sha256(endgueltig).hexdigest()
    gelesen = PdfReader(io.BytesIO(endgueltig))
    deckblatt = gelesen.pages[0].extract_text()
    assert "Vergleichsbericht VB-0001" in deckblatt
    assert "von Frieda" in deckblatt
    assert r"100 % \input{/etc/passwd}" in deckblatt
    assert all("nicht freigegeben" not in s.extract_text() for s in gelesen.pages)
    assert gelesen.metadata is not None
    assert (gelesen.metadata.title, gelesen.metadata.author) == (
        "Vergleichsbericht VB-0001, Fassung 1",
        "Frieda",
    )
    assert set(gelesen.attachments) >= {"lastzyklen.csv"}
    ablage = tmp_path / "pdf"
    ablage.mkdir()
    (ablage / "frei.pdf").write_bytes(endgueltig)

    assert api.post(an_kunden, headers=LEA, json={"empfaenger": KUNDE}).status_code == 403
    assert api.post(an_kunden, headers=PAUL, json={"empfaenger": "  "}).status_code == 422
    morgen = (date.today() + timedelta(days=2)).isoformat()
    zu_frueh = api.post(an_kunden, headers=PAUL, json={"empfaenger": KUNDE, "am": morgen})
    assert zu_frueh.status_code == 422
    weiter = api.post(an_kunden, headers=PAUL, json={"empfaenger": KUNDE, "bemerkung": "per Mail"})
    (eintrag,) = weiter.json()["berichte"][0]["weitergaben"]
    assert (eintrag["empfaenger"], eintrag["art"], eintrag["erfasst_von"]) == (
        KUNDE,
        "weitergegeben",
        "Paul",
    )
    assert api.get("/api/kunden", headers=LEA).json() == [KUNDE]

    # Ein Lauf ändert sich: Zuerst braucht dessen Prüfbericht die Freigabe, dann der Vergleich
    pflege_versuch(zugriff.sitzungen, eins, "Paul", {"auftrag": "A-neu"})
    gesperrt = api.post(weg, headers=PAUL)
    assert (gesperrt.status_code, gesperrt.json()["detail"]) == (
        409,
        "Zu P1-V001 ist der aktuelle Prüfbericht nicht freigegeben",
    )
    assert meldungen("vergleich_ueberholt") == []
    berichte_frei(zugriff, eins)
    assert meldungen("vergleich_ueberholt") == [
        ("pruefen", "VB-0001 ging an Kunden und ist überholt, eine neue Fassung fehlt")
    ]
    zweite, erste = api.post(weg, headers=PAUL).json()["berichte"]
    assert (zweite["nummer"], erste["stand"], erste["aktuell"]) == (2, "freigegeben", False)
    assert api.get(pdf_weg, headers=LEA).content == endgueltig  # die alte bleibt, wie sie war
    neu = PdfReader(
        io.BytesIO(api.get(f"/api/pruefberichte/{zweite['id']}/pdf", headers=LEA).content)
    )
    assert "Änderungen seit Fassung 1" in neu.page_labels
    seite = neu.pages[neu.page_labels.index("Änderungen seit Fassung 1")].extract_text()
    # Der Satz kann über zwei Zeilen gehen
    assert "Alle Kennwerte sind gleich geblieben" in " ".join(seite.split())
    assert "A-neu" in seite
    assert "Fassung 2 freigegeben" in seite
    assert meldungen("weitergabe") == []  # der Kunde wartet erst, wenn es etwas zu geben gibt
    gib_frei(zugriff, zweite["id"], "Frieda", setze=ohne_satz)
    assert meldungen("weitergabe") == [
        ("pruefen", f"VB-0001: {KUNDE} hat Fassung 1, gültig ist Fassung 2")
    ]
    pruefe_pdfa(ablage)


def test_ohne_freigegebene_pruefberichte_entsteht_nichts(
    zugriff: Zugriff, laeufe: tuple[int, int]
) -> None:
    eins, zwei = laeufe
    pflege_versuch(zugriff.sitzungen, zwei, "Paul", {"auftrag": "A-neu"})

    with pytest.raises(NichtAbzulegen, match="Zu P2-V001"):
        lege_vergleich_ab(zugriff, laeufe, "Paul", setze=ohne_satz)
    with pytest.raises(Unpassend):
        lege_vergleich_ab(zugriff, [eins], "Paul", setze=ohne_satz)
    with pytest.raises(LookupError):
        lege_vergleich_ab(zugriff, [eins, 999], "Paul", setze=ohne_satz)
    assert anzahl(zugriff.sitzungen, Vergleich) == 0


def test_derselbe_vergleich_hat_nur_eine_nummer_und_keine_nummer_geht_verloren(
    zugriff: Zugriff, laeufe: tuple[int, int]
) -> None:
    eins, zwei = laeufe

    def scheitert(*_: Any) -> bytes:
        raise SatzFehler("kaputt")

    with pytest.raises(SatzFehler):
        lege_vergleich_ab(zugriff, laeufe, "Paul", setze=scheitert)
    erster = lege_vergleich_ab(zugriff, laeufe, "Paul", setze=ohne_satz)
    nochmals = lege_vergleich_ab(zugriff, laeufe, "Paul", setze=ohne_satz)
    assert (nochmals.vergleich_id, nochmals.neu) == (erster.vergleich_id, False)
    # Ein anderer Bezug ist ein anderer Vergleich: Alle Abweichungen lauten anders
    anders = lege_vergleich_ab(zugriff, (zwei, eins), "Paul", setze=ohne_satz)
    assert anders.vergleich_id != erster.vergleich_id
    with zugriff.sitzungen() as sitzung:
        assert sorted(sitzung.scalars(select(Vergleich.nummer))) == [1, 2]
    # Die Steuerung erstellt nur Prüfberichte zu Läufen
    assert faellige(zugriff.sitzungen) == []


def test_ein_ueberholter_entwurf_laesst_sich_nicht_freigeben(
    zugriff: Zugriff, laeufe: tuple[int, int]
) -> None:
    eins, _ = laeufe
    vergleich = lege_vergleich_ab(zugriff, laeufe, "Paul", setze=ohne_satz)
    with zugriff.sitzungen() as sitzung:
        entwurf = sitzung.scalars(
            select(Pruefbericht.id).where(Pruefbericht.vergleich_id == vergleich.vergleich_id)
        ).one()
    pflege_versuch(zugriff.sitzungen, eins, "Paul", {"auftrag": "A-neu"})

    with pytest.raises(NichtFreizugeben, match="P1-V001"):
        gib_frei(zugriff, entwurf, "Frieda", setze=ohne_satz)
    berichte_frei(zugriff, eins)
    with pytest.raises(NichtFreizugeben, match="haben sich Daten geändert"):
        gib_frei(zugriff, entwurf, "Frieda", setze=ohne_satz)
    neu = erstelle_zum_vergleich(zugriff, vergleich.vergleich_id, "Paul", setze=ohne_satz)
    assert (neu.nummer, neu.neu) == (2, True)
    gib_frei(zugriff, neu.id, "Frieda", setze=ohne_satz)


def test_wem_die_neue_fassung_fehlt(zugriff: Zugriff, laeufe: tuple[int, int]) -> None:
    eins, _ = laeufe
    with zugriff.sitzungen() as sitzung:
        erste = sitzung.scalars(
            select(Pruefbericht.id).where(Pruefbericht.versuch_id == eins)
        ).one()

    def offen() -> list[tuple[str, int | None, int]]:
        with zugriff.sitzungen() as sitzung:
            return [(a.empfaenger, a.hat, a.gilt.nummer) for a in ausstehende(sitzung)]

    halte_fest(zugriff.sitzungen, erste, KUNDE, "Paul")
    halte_fest(zugriff.sitzungen, erste, " beispiel  antriebe ag", "Paul")  # derselbe Kunde
    halte_fest(zugriff.sitzungen, erste, "Muster Getriebe GmbH", "Paul")
    with zugriff.sitzungen() as sitzung:
        assert kunden(sitzung) == [KUNDE, "Muster Getriebe GmbH"]
    assert offen() == []

    pflege_versuch(zugriff.sitzungen, eins, "Paul", {"auftrag": "A-neu"})
    assert offen() == []
    zweite = berichte_frei(zugriff, eins)
    assert offen() == [(KUNDE, 1, 2), ("Muster Getriebe GmbH", 1, 2)]

    halte_fest(zugriff.sitzungen, zweite, KUNDE, "Paul")
    with pytest.raises(Unpassend, match="Warum"):
        halte_fest(zugriff.sitzungen, zweite, "Muster Getriebe GmbH", "Paul", art="nicht_noetig")
    halte_fest(
        zugriff.sitzungen,
        zweite,
        "Muster Getriebe GmbH",
        "Paul",
        art="nicht_noetig",
        bemerkung="nur der Auftrag ist anders",
    )
    assert offen() == []

    pflege_versuch(zugriff.sitzungen, eins, "Paul", {"auftrag": "A-noch-neuer"})
    berichte_frei(zugriff, eins)
    # Ohne Fassung 2 hat der zweite Kunde noch immer die erste
    assert offen() == [(KUNDE, 2, 3), ("Muster Getriebe GmbH", 1, 3)]


def test_jede_handlung_steht_unter_der_kennung_der_person(
    zugriff: Zugriff, bucket: str, laeufe: tuple[int, int]
) -> None:
    eins, _ = laeufe
    paul = Handelnd("Paul", "k-paul", "pruefen")
    # Dieselbe Person nach einer Heirat, und eine andere, die gleich heisst
    spaeter = Handelnd("Paul Neuname", "k-paul", "fachverantwortung")
    anderer = Handelnd("Paul", "k-anderer", "pruefen")
    pflege_versuch(zugriff.sitzungen, eins, paul, {"auftrag": "A-neu"})
    pflege_versuch(zugriff.sitzungen, eins, anderer, {"projekt": "vom anderen"})
    abgleich(zugriff, wer=paul)
    vorschlag = schlage_vor(
        zugriff.sitzungen,
        messprogramm="RigControl",
        pruefstand="P1",
        inhalt={"ohne": ["T"]},
        wer=paul,
    )
    gib_regel_frei(zugriff.sitzungen, vorschlag, spaeter)  # stösst die Dateien neu an
    for nummer in offene(zugriff.sitzungen):
        verarbeite(zugriff, nummer)
    for versuch in laeufe:
        fassung = erstelle(zugriff, versuch, paul, setze=ohne_satz)
        if fassung.neu:
            gib_frei(zugriff, fassung.id, spaeter, setze=ohne_satz)
    lege_vergleich_ab(zugriff, laeufe, paul, setze=ohne_satz)
    halte_fest(zugriff.sitzungen, berichte_frei_id(zugriff.sitzungen, eins), KUNDE, paul)
    with zugriff.sitzungen.begin() as sitzung:
        sitzung.add(Rechenvorschrift(version="9.9.9"))
    gib_vorschrift_frei(zugriff.sitzungen, "9.9.9", spaeter)

    api = TestClient(anwendung(zugriff, bucket, lokal.verfahren(PERSONEN)))
    gefunden = api.get("/api/ich/handlungen", headers=PAUL).json()

    texte = [h["was"] for h in gefunden]
    for erwartet in (
        "P1-V001: auftrag geändert",
        "Abgleich ausgelöst",
        "Regel RigControl an P1, Fassung 1 vorgeschlagen",
        "Regel RigControl an P1, Fassung 1 freigegeben",
        "P1-V001: Bericht, Fassung 2 erstellt",
        "P1-V001: Bericht, Fassung 2 freigegeben",
        "VB-0001 angelegt",
        "VB-0001: Bericht, Fassung 1 erstellt",
        f"P1-V001: Bericht, Fassung 2: Weitergabe an {KUNDE} eingetragen",
        "Rechenvorschrift 9.9.9 freigegeben",
    ):
        assert erwartet in texte, texte
    assert any(": Neue Regel: RigControl an P1" in t for t in texte)  # das Ereignis der Datei
    assert not any("projekt" in t for t in texte)  # gleicher Name, andere Person
    freigaben = {h["rolle"] for h in gefunden if h["was"].endswith("freigegeben")}
    assert freigaben == {"fachverantwortung"}
    assert {h["name"] for h in gefunden} == {"Paul", "Paul Neuname"}
    assert api.get("/api/ich/handlungen", headers=LEA).json() == []


def berichte_frei_id(sitzungen: Sitzungen, versuch: int) -> int:
    """Die jüngste freigegebene Fassung zu einem Lauf."""
    with sitzungen() as sitzung:
        return (
            sitzung.scalars(
                select(Pruefbericht.id)
                .where(Pruefbericht.versuch_id == versuch, Pruefbericht.freigegeben_am.is_not(None))
                .order_by(Pruefbericht.nummer.desc())
            ).first()
            or 0
        )
