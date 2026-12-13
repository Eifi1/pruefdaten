"""Was nur über Paketgrenzen hinweg prüfbar ist."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import pruefdaten_agent
import pruefdaten_plattform
from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_plattform.regeln import NACH_NAME
from pruefdaten_plattform.untersuchen import Untersuchung, untersuche
from pruefdaten_schnittstelle.aufruf import beschreibung_ohne_umgebung
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import FORMEN, schreibe_lastzyklus


@pytest.mark.parametrize("programm", sorted(FORMEN))
def test_regeln_kennen_die_kanaele_des_simulierten_pruefstands(programm: str) -> None:
    form, regel = FORMEN[programm], NACH_NAME[programm]

    assert regel.gruppe == form.gruppe
    assert regel.kanaele == {kanal: signal for signal, kanal in form.kanaele.items()}
    for name, eigenschaft in regel.stammdaten.items():
        assert form.stammdaten[name.removesuffix("_id")] == eigenschaft


def test_uebergabedienst_und_plattform_meinen_dieselbe_ablage(tmp_path: Path) -> None:
    """Beide Pakete kennen einander nicht. Die Ablage im Speicher ist ihre Abmachung."""
    gemeinsam = ("ROHDATEN", "QUITTUNG", "MELDUNGEN", "LEBENSZEICHEN", "ENTSCHEIDE")
    for ablage in (*gemeinsam, "UEBERGEBEN", "VERWERFEN", "ABGEBROCHEN"):
        assert getattr(pruefdaten_agent, ablage) == getattr(pruefdaten_plattform, ablage)
    for schluessel in ("schluessel_meldung", "schluessel_entscheid"):
        assert getattr(pruefdaten_agent, schluessel)("P1", "a.tdms.tmp") == getattr(
            pruefdaten_plattform, schluessel
        )("P1", "a.tdms.tmp")
    assert pruefdaten_agent.schluessel_quittung(
        "rohdaten/P1/x.tdms", "ab12"
    ) == pruefdaten_plattform.schluessel_quittung("rohdaten/P1/x.tdms", "ab12")

    einstellung = Einstellung(
        pruefstand="P1",
        ordner=tmp_path,
        journal=tmp_path / "journal.sqlite",
        endpunkt="http://unbenutzt",
        bucket="unbenutzt",
    )
    journal = Journal(einstellung.journal)
    dienst = Uebergabe(einstellung, None, journal)  # type: ignore[arg-type]
    schluessel = dienst._neuer_schluessel("P1-V001_0001.tdms", datetime.now(UTC).timestamp())
    journal.schliesse()

    assert pruefdaten_plattform.pruefstand_aus(schluessel) == "P1"


@pytest.mark.parametrize("nummer", [0, 1, 2])
def test_plattform_wertet_die_dateien_des_simulierten_pruefstands_aus(
    nummer: int, tmp_path: Path
) -> None:
    dauerlauf = dauerlaeufe(gesamt=20)[nummer]
    pfad = schreibe_lastzyklus(dauerlauf, 2, tmp_path, zufall(1, dauerlauf, 2))

    befund = untersuche(pfad, dauerlauf.pruefstand)

    assert isinstance(befund, Untersuchung), befund
    assert befund.stammdaten.messprogramm == dauerlauf.programm
    assert befund.stammdaten.versuch == dauerlauf.versuch
    assert befund.stammdaten.lastzyklus == 2
    assert befund.stammdaten.startzeit == dauerlauf.beginn(2).replace(tzinfo=UTC)
    k = befund.kennwerte
    assert k.datei.dauer_s == pytest.approx(dauerlauf.dauer_s)
    assert k.zusatz["kraft_ist", "hauptfrequenz"] == pytest.approx(dauerlauf.frequenz_hz)
    assert k.grund["kraft_soll"].maximum == pytest.approx(dauerlauf.lastamplitude_n, rel=0.01)
    assert k.datei.anzahl_schwingspiele == round(dauerlauf.dauer_s * dauerlauf.frequenz_hz)


def test_oberflaeche_kennt_die_schnittstelle_wie_sie_ist() -> None:
    """Die Typen der Oberfläche entstehen aus dieser Datei. Nach einer Änderung: make typen."""
    abgelegt = json.loads(Path("oberflaeche/src/api/openapi.json").read_text())

    assert abgelegt == json.loads(json.dumps(beschreibung_ohne_umgebung()))
