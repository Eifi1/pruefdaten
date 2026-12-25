"""Was nur über Paketgrenzen hinweg prüfbar ist."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from infra import einrichten

import pruefdaten_agent
import pruefdaten_plattform
from pruefdaten_agent import journal as agent_journal
from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Journal
from pruefdaten_agent.mitlesen import Mitlesen
from pruefdaten_fachlogik.verzeichnis import REGELKREISE
from pruefdaten_plattform import eingang, rueckweg
from pruefdaten_plattform.grenzen import pruefe
from pruefdaten_plattform.regeln import GRUNDSTOCK
from pruefdaten_plattform.untersuchen import Untersuchung, untersuche
from pruefdaten_plattform.vorgabe import vorgabe
from pruefdaten_schnittstelle.aufruf import beschreibung_ohne_umgebung
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import FORMEN, schreibe_lastzyklus

NACH_NAME = {p.name: p for p in GRUNDSTOCK}


@pytest.mark.parametrize("programm", sorted(FORMEN))
def test_regeln_kennen_die_kanaele_des_simulierten_pruefstands(programm: str) -> None:
    form, regel = FORMEN[programm], NACH_NAME[programm]

    assert regel.gruppe == form.gruppe
    assert regel.kanaele == {kanal: signal for signal, kanal in form.kanaele.items()}
    for name, eigenschaft in regel.stammdaten.items():
        assert form.stammdaten[name.removesuffix("_id")] == eigenschaft


def test_uebergabedienst_und_plattform_meinen_dieselbe_ablage(tmp_path: Path) -> None:
    """Beide Pakete kennen einander nicht. Die Ablage im Speicher ist ihre Abmachung."""
    gemeinsam = (
        "ROHDATEN",
        "QUITTUNG",
        "MELDUNGEN",
        "LEBENSZEICHEN",
        "ENTSCHEIDE",
        "BERICHTE",
        "VORGABEN",
    )
    merkmale = ("UEBERGEBEN", "VERWERFEN", "ABGEBROCHEN", "FERTIG_SEIT")
    for ablage in (*gemeinsam, *merkmale):
        assert getattr(pruefdaten_agent, ablage) == getattr(pruefdaten_plattform, ablage)
    # Was ein Bericht nennt
    for art in ("ABGEHOLT", "GELOESCHT", "WIEDER_DA"):
        assert getattr(agent_journal, art) == getattr(rueckweg, art)
    assert pruefdaten_agent.schluessel_vorgabe("P1") == pruefdaten_plattform.schluessel_vorgabe(
        "P1"
    )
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


@pytest.mark.parametrize("nummer", [0, 1, 2, 3])
def test_plattform_wertet_die_dateien_des_simulierten_pruefstands_aus(
    nummer: int, tmp_path: Path
) -> None:
    dauerlauf = dauerlaeufe(gesamt=20)[nummer]
    pfad = schreibe_lastzyklus(dauerlauf, 2, tmp_path, zufall(1, dauerlauf, 2))

    befund = untersuche(pfad, dauerlauf.pruefstand, GRUNDSTOCK)

    assert isinstance(befund, Untersuchung), befund
    assert befund.stammdaten.messprogramm == dauerlauf.programm
    assert befund.stammdaten.versuch == dauerlauf.versuch
    assert befund.stammdaten.lastzyklus == 2
    assert befund.stammdaten.startzeit == dauerlauf.beginn(2).replace(tzinfo=UTC)
    k = befund.kennwerte
    assert k.datei.dauer_s == pytest.approx(dauerlauf.dauer_s)
    assert k.zusatz["kraft_ist", "hauptfrequenz"] == pytest.approx(dauerlauf.frequenz_hz)
    if "kraft_soll" in k.grund:  # P5 regelt den Weg und misst die Kraft nur
        soll = k.grund["kraft_soll"].maximum
        assert soll == pytest.approx(dauerlauf.lastamplitude_n, rel=0.01)
    assert k.datei.anzahl_schwingspiele == round(dauerlauf.dauer_s * dauerlauf.frequenz_hz)


@pytest.mark.parametrize("fehler", [0.0, 0.1], ids=["gut", "regelabweichung"])
def test_fuenf_regelkreise_an_einem_pruefstand(fehler: float, tmp_path: Path) -> None:
    """P5 regelt Weg, Drehmoment, Druck, Temperatur und Feuchte. Kraft kommt in kN, Druck in
    MPa an, gerechnet wird in N und bar. Mitlesen und Auswertung sind sich einig."""
    p5 = dauerlaeufe(gesamt=20)[3]
    pfad = schreibe_lastzyklus(p5, 1, tmp_path, zufall(1, p5, 1), regelfehler=fehler)
    befund = untersuche(pfad, "P5", GRUNDSTOCK)
    roh = vorgabe("P5", NACH_NAME[p5.programm])
    assert isinstance(befund, Untersuchung), befund
    assert roh is not None
    k = befund.kennwerte
    mitgelesen = {m["regelkreis"]: m for m in Mitlesen().lies(pfad, json.loads(roh))}

    assert set(k.regelguete) == {"weg", "drehmoment", "druck", "temperatur", "feuchte"}
    assert mitgelesen.keys() == k.regelguete.keys()
    assert k.grund["druck_ist"].mittelwert == pytest.approx(100.0, rel=0.01)
    if fehler == 0.0:  # sonst bewegt sich der Prüfling weniger weit
        assert k.grund["kraft_ist"].maximum == pytest.approx(5000.0, rel=0.03)
    for name, r in k.regelguete.items():
        soll = k.grund[next(c.soll_signal for c in REGELKREISE if c.name == name)]
        anteil = r.groesste_abweichung / ((soll.maximum - soll.minimum) / 2)
        assert mitgelesen[name]["r2"] == pytest.approx(r.r2, rel=1e-6)
        assert (pruefe(name, r.r2, anteil) is None) == (fehler == 0.0)


def test_oberflaeche_kennt_die_schnittstelle_wie_sie_ist() -> None:
    """Die Typen der Oberfläche entstehen aus dieser Datei. Nach einer Änderung: make typen."""
    abgelegt = json.loads(Path("oberflaeche/src/api/openapi.json").read_text())

    assert abgelegt == json.loads(json.dumps(beschreibung_ohne_umgebung()))


def test_der_speicher_meldet_alles_was_der_eingang_versteht() -> None:
    assert einrichten.VORSAETZE == eingang.VORSAETZE


def test_eine_simulierte_regelabweichung_reisst_die_grenzen(tmp_path: Path) -> None:
    """Der Störfall des simulierten Prüfstands und die Grenzen der Überwachung passen."""
    p1 = dauerlaeufe(gesamt=20)[0]
    normal = untersuche(
        schreibe_lastzyklus(p1, 1, tmp_path / "a", zufall(1, p1, 1)), "P1", GRUNDSTOCK
    )
    schlecht = untersuche(
        schreibe_lastzyklus(p1, 1, tmp_path / "b", zufall(1, p1, 1), regelfehler=0.1),
        "P1",
        GRUNDSTOCK,
    )

    assert isinstance(normal, Untersuchung)
    assert isinstance(schlecht, Untersuchung)

    def befund(u: Untersuchung) -> str | None:
        kraft = u.kennwerte.regelguete["kraft"]
        soll = u.kennwerte.grund["kraft_soll"]
        return pruefe(
            "kraft", kraft.r2, kraft.groesste_abweichung / ((soll.maximum - soll.minimum) / 2)
        )

    assert befund(normal) is None
    assert befund(schlecht) is not None


@pytest.mark.parametrize("nr", [0, 1, 2], ids=["RigControl", "TestSuite", "DuraLab"])
@pytest.mark.parametrize("fehler", [0.0, 0.1], ids=["gut", "regelabweichung"])
def test_mitlesen_und_auswertung_rechnen_dieselbe_regelguete(
    nr: int, fehler: float, tmp_path: Path
) -> None:
    """Was der Übergabedienst während der Messung rechnet, stimmt am Ende mit der Fachlogik."""
    d = dauerlaeufe(gesamt=20)[nr]
    pfad = schreibe_lastzyklus(d, 1, tmp_path, zufall(1, d, 1), regelfehler=fehler)
    roh = vorgabe(d.pruefstand, NACH_NAME[d.programm])
    assert roh is not None

    (mitgelesen,) = Mitlesen().lies(pfad, json.loads(roh))
    befund = untersuche(pfad, d.pruefstand, GRUNDSTOCK)

    assert isinstance(befund, Untersuchung)
    kraft = befund.kennwerte.regelguete["kraft"]
    soll = befund.kennwerte.grund["kraft_soll"]
    assert mitgelesen["r2"] == pytest.approx(kraft.r2, rel=1e-9)
    assert mitgelesen["abweichung_anteil"] == pytest.approx(
        kraft.groesste_abweichung / ((soll.maximum - soll.minimum) / 2), rel=1e-9
    )
    assert mitgelesen["werte"] == kraft.anzahl_werte


def test_alte_lebenszeichen_raeumt_der_speicher_auf() -> None:
    """Nur unter lebenszeichen/: Messdateien und Berichte behalten jede Fassung."""
    (regel,) = einrichten.AUFRAEUMEN["Rules"]

    assert regel["Filter"] == {"Prefix": f"{pruefdaten_plattform.LEBENSZEICHEN}/"}
    assert regel["NoncurrentVersionExpiration"] == {"NoncurrentDays": 1}
