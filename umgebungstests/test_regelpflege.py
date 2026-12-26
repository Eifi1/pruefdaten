"""Regeln ändern: vorschlagen, an den Dateien ansehen, freigeben, neu untersuchen."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from sqlalchemy import select
from umgebungstests.hilfen import Hochladen

from pruefdaten_datenbank.modelle import Datei, Ereignis, Untersuchung
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.regeln import GRUNDSTOCK
from pruefdaten_plattform.regelpflege import (
    Fund,
    Ungueltig,
    gib_frei,
    ohne_zuordnung,
    schlage_vor,
    verwirf,
    vorschau,
)
from pruefdaten_plattform.regelwerk import als_inhalt, lade_regelwerk
from pruefdaten_plattform.verarbeiten import offene, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

P3 = dauerlaeufe(gesamt=20)[2]
TESTSUITE = next(p for p in GRUNDSTOCK if p.name == "TestSuite")


@pytest.fixture
def liefere(zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path) -> Any:
    """Legt eine Datei unter dem Schlüssel ab, verbucht und verarbeitet sie."""

    def liefern(pfad: Path, schluessel: str) -> int:
        lade_hoch(pfad, schluessel)
        datei_id = verbuche(zugriff, schluessel).datei_id
        assert datei_id is not None
        verarbeite_alle(zugriff, [datei_id])
        return datei_id

    return liefern


def laeufe(sitzungen: Sitzungen, datei_id: int) -> list[Untersuchung]:
    with sitzungen() as sitzung:
        return list(
            sitzung.scalars(
                select(Untersuchung)
                .where(Untersuchung.datei_id == datei_id)
                .order_by(Untersuchung.id)
            )
        )


def test_eine_ausnahme_vom_vorschlag_bis_zur_neuen_untersuchung(
    zugriff: Zugriff, liefere: Any, tmp_path: Path
) -> None:
    """An P3 soll die Temperatur nicht mehr zählen, etwa weil der Fühler defekt ist."""
    pfad = schreibe_lastzyklus(P3, 1, tmp_path, zufall(1, P3, 1))
    datei_id = liefere(pfad, "rohdaten/P3/2026/03/04/P3-V001_0001.tdms")

    regel_id = schlage_vor(
        zugriff.sitzungen,
        messprogramm="DuraLab",
        pruefstand="P3",
        inhalt={"ohne": ["T"]},
        wer="Paul",
        bemerkung="Temperaturfühler defekt",
    )

    (gelesen,) = vorschau(zugriff.sitzungen, regel_id).dateien
    assert gelesen.datei_id == datei_id
    assert "temperatur" in gelesen.vorher.signale
    assert "temperatur" not in gelesen.nachher.signale
    assert gelesen.aendert
    with zugriff.sitzungen() as sitzung:  # noch gilt die alte Regel
        assert lade_regelwerk(sitzung).herkunft("DuraLab", "P3")[1] is None

    frei = gib_frei(zugriff.sitzungen, regel_id, "Frieda")

    assert (frei.fassung, frei.angestossen) == (1, [datei_id])
    assert offene(zugriff.sitzungen) == [datei_id]
    with zugriff.sitzungen() as sitzung:
        grund = sitzung.scalars(
            select(Ereignis.grund).where(Ereignis.datei_id == datei_id).order_by(Ereignis.id)
        ).all()[-1]
        assert lade_regelwerk(sitzung).herkunft("DuraLab", "P3")[1] == regel_id
    assert grund == "Neue Regel: DuraLab an P3, Fassung 1"
    verarbeite_alle(zugriff, [datei_id])
    erster, zweiter = laeufe(zugriff.sitzungen, datei_id)
    assert (erster.ausnahme_id, zweiter.ausnahme_id) == (None, regel_id)
    assert zweiter.ergebnis == "geprueft"


def test_ein_neues_messprogramm_fuer_die_quarantaene(
    zugriff: Zugriff, liefere: Any, tmp_path: Path
) -> None:
    schluessel = "rohdaten/P4/2026/03/04/log_0001.tdms"
    datei_id = liefere(schreibe_fremd(tmp_path / "P4", np.random.default_rng(4)), schluessel)
    with zugriff.sitzungen() as sitzung:
        assert ohne_zuordnung(sitzung) == [Fund(None, "Log", None, ["P4"], 1, ["load", "stroke"])]

    regel_id = schlage_vor(
        zugriff.sitzungen,
        messprogramm="LogMaster",
        pruefstand=None,
        inhalt={
            "gruppe": "Log",
            "kanaele": {"load": "kraft_ist", "stroke": "weg"},
            "pflicht": ["load"],
            "stammdaten": {"pruefstand": "bench", "versuch_id": "run"},
        },
        wer="Paul",
    )
    (gelesen,) = vorschau(zugriff.sitzungen, regel_id).dateien
    gib_frei(zugriff.sitzungen, regel_id, "Frieda")
    verarbeite_alle(zugriff, [datei_id])

    # Die Regel erkennt die Datei jetzt. Lesen lässt sie sich trotzdem nicht: Ohne Zeitkanal
    # braucht es die Zeitachse am Kraftkanal, und die fehlt. Das zeigte schon die Vorschau.
    assert gelesen.vorher.fehler == "Keine Regel passt auf die Datei (Gruppen: Log)"
    assert gelesen.nachher.fehler == "Die Zeitachse fehlt in den Eigenschaften des Kraftkanals"
    with zugriff.sitzungen() as sitzung:
        datei = sitzung.get_one(Datei, datei_id)
        assert (datei.status, datei.quarantaene_grund) == (
            "quarantaene",
            "Die Zeitachse fehlt in den Eigenschaften des Kraftkanals",
        )


def test_was_so_nicht_gelten_kann_wird_abgelehnt(sitzungen: Sitzungen) -> None:
    with pytest.raises(Ungueltig) as fehler:
        schlage_vor(
            sitzungen,
            messprogramm="Neu",
            pruefstand=None,
            inhalt={
                "gruppe": "X",
                "kanaele": {"a": "kraft_ist", "b": "kraft_ist", "c": "druck"},
                "pflicht": [],
                "stammdaten": {"pruefstand": "rig"},
            },
            wer="Paul",
        )
    assert fehler.value.gruende == [
        "Unbekanntes Signal «druck» für den Kanal «c»",
        "Das Signal «kraft_ist» ist mehreren Kanälen zugeordnet: a, b",
        "Es braucht mindestens einen Pflichtkanal, sonst passt jede Datei",
        "Im Dateikopf fehlt die Angabe für «versuch_id»",
    ]

    with pytest.raises(Ungueltig, match="«TestSuite» erkennt Dateien genauso"):
        schlage_vor(
            sitzungen,
            messprogramm="TestSuite 2",
            pruefstand=None,
            inhalt=als_inhalt(TESTSUITE),
            wer="Paul",
        )
    with pytest.raises(Ungueltig, match="kennt die Einheit «kp» nicht"):
        schlage_vor(
            sitzungen,
            messprogramm="TestSuite",
            pruefstand="P2",
            inhalt={"feste_einheiten": {"Force": "kp"}},
            wer="Paul",
        )
    with pytest.raises(Ungueltig, match="Pflichtkanal «Force» lässt sich"):
        schlage_vor(
            sitzungen,
            messprogramm="TestSuite",
            pruefstand="P2",
            inhalt={"ohne": ["Force"]},
            wer="Paul",
        )


def test_ein_neuer_vorschlag_loest_den_offenen_ab(sitzungen: Sitzungen) -> None:
    erster = schlage_vor(
        sitzungen,
        messprogramm="TestSuite",
        pruefstand="P2",
        inhalt={"ohne": ["Temperature"]},
        wer="Paul",
    )
    zweiter = schlage_vor(
        sitzungen,
        messprogramm="TestSuite",
        pruefstand="P2",
        inhalt={"ohne": ["Velocity"]},
        wer="Paul",
    )

    with pytest.raises(LookupError, match="kein offener Vorschlag"):
        gib_frei(sitzungen, erster, "Frieda")
    verwirf(sitzungen, zweiter)
    with pytest.raises(LookupError, match="kein offener Vorschlag"):
        gib_frei(sitzungen, zweiter, "Frieda")


def test_ohne_zeitkanal_muss_der_kraftkanal_ein_pflichtkanal_sein(sitzungen: Sitzungen) -> None:
    """An ihm steht dann die Zeitachse. Fehlte er in einer Datei, liesse sie sich nicht lesen."""
    inhalt = als_inhalt(TESTSUITE) | {"pflicht": ["Displacement"]}

    with pytest.raises(Ungueltig, match="Kraftkanal «Force»"):
        schlage_vor(sitzungen, messprogramm="TestSuite", pruefstand=None, inhalt=inhalt, wer="Paul")
