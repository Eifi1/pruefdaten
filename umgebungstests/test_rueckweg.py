"""Die Berichte des Übergabedienstes in der Buchführung: einmal, in jeder Reihenfolge."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from umgebungstests.hilfen import Hochladen, Sitzungen, fassungen

from pruefdaten_datenbank.modelle import Bericht
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verbuchen import abgleich, verbuche

SCHLUESSEL = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"
INHALT = b"Messdaten"
SUMME = hashlib.sha256(INHALT).hexdigest()
T0 = datetime(2026, 3, 4, 8, 0, tzinfo=UTC)


def lege_bericht_ab(speicher: S3Speicher, name: str, *ereignisse: dict[str, Any]) -> str:
    schluessel = f"berichte/P1/2026/03/04/{name}.json"
    inhalt = {"pruefstand": "P1", "zeit": T0.isoformat(), "ereignisse": list(ereignisse)}
    speicher.schreibe(schluessel, json.dumps(inhalt).encode())
    return schluessel


def ereignis(art: str, stunden: float, **mehr: str) -> dict[str, Any]:
    am = (T0 + timedelta(hours=stunden)).isoformat()
    return {"art": art, "schluessel": SCHLUESSEL, "sha256": SUMME, "am": am, **mehr}


def verbucht(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    pfad = tmp_path / "lauf.tdms"
    pfad.write_bytes(INHALT)
    lade_hoch(pfad, SCHLUESSEL)
    verbuche(sitzungen, speicher, SCHLUESSEL)


def test_abholen_und_loeschen_stehen_an_der_fassung(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    bericht = lege_bericht_ab(
        speicher,
        "080000",
        ereignis("abgeholt", 1),
        ereignis("geloescht", 2, grund="platzmangel"),
    )

    ergebnis = verbuche_bericht(sitzungen, speicher, bericht)

    assert ergebnis is not None
    assert (ergebnis.ereignisse, ergebnis.unbekannt) == (2, 0)
    (f,) = fassungen(sitzungen, SCHLUESSEL)
    assert f.abgeholt_am == T0 + timedelta(hours=1)
    assert (f.lokal_geloescht_am, f.lokal_geloescht_grund) == (
        T0 + timedelta(hours=2),
        "platzmangel",
    )


def test_ein_bericht_zaehlt_nur_einmal(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    bericht = lege_bericht_ab(speicher, "080000", ereignis("abgeholt", 1))

    assert verbuche_bericht(sitzungen, speicher, bericht) is not None
    assert verbuche_bericht(sitzungen, speicher, bericht) is None
    with sitzungen() as sitzung:
        assert sitzung.query(Bericht).count() == 1


def test_in_falscher_reihenfolge_entscheidet_die_zeit(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    """Gelöscht, wieder da, wieder gelöscht: Die Berichte kommen verkehrt herum an."""
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    berichte = [
        lege_bericht_ab(speicher, "080000", ereignis("abgeholt", 1), ereignis("geloescht", 2)),
        lege_bericht_ab(speicher, "090000", ereignis("wieder_da", 3)),
        lege_bericht_ab(speicher, "100000", ereignis("geloescht", 4, grund="frist")),
    ]

    for bericht in reversed(berichte):
        verbuche_bericht(sitzungen, speicher, bericht)

    (f,) = fassungen(sitzungen, SCHLUESSEL)
    assert f.abgeholt_am == T0 + timedelta(hours=1)
    assert (f.lokal_geloescht_am, f.lokal_geloescht_grund) == (T0 + timedelta(hours=4), "frist")


def test_wieder_da_macht_das_loeschen_rueckgaengig(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    erster = lege_bericht_ab(speicher, "080000", ereignis("geloescht", 2, grund="frist"))
    zweiter = lege_bericht_ab(speicher, "090000", ereignis("wieder_da", 3))

    verbuche_bericht(sitzungen, speicher, erster)
    verbuche_bericht(sitzungen, speicher, zweiter)

    (f,) = fassungen(sitzungen, SCHLUESSEL)
    assert (f.lokal_geloescht_am, f.lokal_geloescht_grund) == (None, None)


def test_eine_unbekannte_fassung_wird_gezaehlt(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    fremd = {**ereignis("abgeholt", 1), "sha256": "0" * 64}
    bericht = lege_bericht_ab(speicher, "080000", fremd)

    ergebnis = verbuche_bericht(sitzungen, speicher, bericht)

    assert ergebnis is not None
    assert ergebnis.unbekannt == 1
    (f,) = fassungen(sitzungen, SCHLUESSEL)
    assert f.abgeholt_am is None


def test_der_abgleich_holt_verlorene_berichte_nach(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    verbucht(sitzungen, speicher, lade_hoch, tmp_path)
    schon = lege_bericht_ab(speicher, "080000", ereignis("abgeholt", 1))
    verbuche_bericht(sitzungen, speicher, schon)
    verloren = lege_bericht_ab(speicher, "090000", ereignis("geloescht", 2, grund="frist"))

    lauf = abgleich(sitzungen, speicher)

    assert lauf.berichte == [verloren]
    (f,) = fassungen(sitzungen, SCHLUESSEL)
    assert f.lokal_geloescht_am == T0 + timedelta(hours=2)
    assert abgleich(sitzungen, speicher).berichte == []
