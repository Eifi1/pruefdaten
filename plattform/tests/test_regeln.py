import pytest

from pruefdaten_plattform import regeln
from pruefdaten_plattform.regeln import Kanal, Wert


def kanaele(gruppe: str, *namen: str, **eigenschaften: Wert) -> list[Kanal]:
    return [{"gruppe": gruppe, "kanal": n, "eigenschaften": eigenschaften} for n in namen]


def test_erkennt_die_drei_programme() -> None:
    assert (
        regeln.klassifiziere(kanaele("Messung", "Zeit_s", "Kraft_Soll_N", "Kraft_Ist_N", "Weg_mm"))
        == "RigControl"
    )
    assert (
        regeln.klassifiziere(kanaele("Data", "Force", "Displacement", "Temperature")) == "TestSuite"
    )
    assert regeln.klassifiziere(kanaele("raw", "t", "F", "s", "T", "cycle")) == "DuraLab"


def test_fremde_struktur_ist_unbekannt() -> None:
    assert regeln.klassifiziere(kanaele("Log", "load", "stroke")) == regeln.UNBEKANNT
    assert regeln.klassifiziere([]) == regeln.UNBEKANNT


def test_richtige_kanaele_in_falscher_gruppe_reichen_nicht() -> None:
    assert regeln.klassifiziere(kanaele("Data", "Zeit_s", "Kraft_Ist_N")) == regeln.UNBEKANNT


def test_stammdaten_werden_einheitlich_benannt() -> None:
    b = regeln.beschreibe(
        {"Station": "PS05", "Run": "PS05-V001", "Part": "LG-1"}, kanaele("raw", "t", "F")
    )
    assert (b["software"], b["pruefstand"], b["versuch_id"], b["pruefling"]) == (
        "DuraLab",
        "PS05",
        "PS05-V001",
        "LG-1",
    )
    assert b["wf_schritt"] is None  # DuraLab hat einen Zeitkanal


def test_waveform_liefert_die_zeitachse() -> None:
    k = kanaele("Data", "Force", wf_start_offset="0.0", wf_increment="0.002")
    b = regeln.beschreibe({"rig": "PS03", "test_id": "PS03-V001", "specimen": "LG-2"}, k)
    assert b["software"] == "TestSuite"
    assert (b["wf_start"], b["wf_schritt"]) == (0.0, 0.002)


def test_jede_regel_bildet_auf_ein_bekanntes_signal_ab() -> None:
    for _software, _gruppe, _kanal, signal in regeln.zuordnung():
        assert signal in regeln.SIGNALE


def test_zeitachse_aus_den_eigenschaften_des_kraftkanals() -> None:
    k = kanaele("Data", "Force", "Displacement", wf_start_offset=0.0, wf_increment=0.002)
    kopf: dict[str, Wert] = {"rig": "P2", "order": "A-2026-018", "test_id": "P2-V001", "block": 3}
    b = regeln.beschreibe(kopf, k)
    assert b["software"] == "TestSuite"
    assert b["pruefstand"] == "P2"
    assert b["auftrag"] == "A-2026-018"
    assert b["lastzyklus"] == 3
    assert b["pruefling"] is None  # steht nicht im Dateikopf
    assert b["wf_schritt"] == 0.002


def test_unbekannte_datei_hat_keine_stammdaten() -> None:
    b = regeln.beschreibe({"bench": "P4"}, kanaele("Log", "load"))
    assert b["software"] == regeln.UNBEKANNT
    assert b["pruefstand"] is None


def test_startzeit_aus_dem_dateikopf_oder_vom_kraftkanal() -> None:
    aus_dem_kopf = regeln.beschreibe(
        {"Pruefstand": "P1", "Startzeit": "2026-03-04T08:00:00"},
        kanaele("Messung", "Zeit_s", "Kraft_Ist_N"),
    )
    vom_kanal = regeln.beschreibe(
        {"rig": "P2"},
        kanaele("Data", "Force", wf_increment=0.002, wf_start_time="2026-03-04T08:00:30+00:00"),
    )

    assert aus_dem_kopf["startzeit"] == "2026-03-04T08:00:00"
    assert vom_kanal["startzeit"] == "2026-03-04T08:00:30+00:00"


def test_ohne_zeitachse_laesst_sich_die_datei_nicht_beschreiben() -> None:
    with pytest.raises(ValueError, match="Zeitachse fehlt"):
        regeln.beschreibe({"rig": "P2"}, kanaele("Data", "Force"))


def test_einheiten_stehen_am_kanal() -> None:
    k = [
        *kanaele("Messung", "Zeit_s"),
        *kanaele("Messung", "Kraft_Ist_N", Einheit="kN"),
        *kanaele("Messung", "Weg_mm", Einheit="mm"),
        *kanaele("Andere", "Temp_C", Einheit="K"),
    ]

    assert regeln.einheiten("RigControl", k) == {"kraft_ist": "kN", "weg": "mm"}
    assert regeln.einheiten("DuraLab", kanaele("raw", "F", Einheit="kN")) == {}
