from dataclasses import replace

import pytest

from pruefdaten_plattform import regeln
from pruefdaten_plattform.regeln import GRUNDSTOCK, Ausnahme, Kanal, Regelwerk, Wert

G = GRUNDSTOCK
NACH_NAME = {p.name: p for p in GRUNDSTOCK}


def kanaele(gruppe: str, *namen: str, **eigenschaften: Wert) -> list[Kanal]:
    return [{"gruppe": gruppe, "kanal": n, "eigenschaften": eigenschaften} for n in namen]


def test_erkennt_die_drei_programme() -> None:
    rig = kanaele("Messung", "Zeit_s", "Kraft_Soll_N", "Kraft_Ist_N", "Weg_mm")
    assert regeln.klassifiziere(rig, G) == "RigControl"
    assert regeln.klassifiziere(kanaele("Data", "Force", "Displacement", "Temperature"), G) == (
        "TestSuite"
    )
    assert regeln.klassifiziere(kanaele("raw", "t", "F", "s", "T", "cycle"), G) == "DuraLab"


def test_fremde_struktur_ist_unbekannt() -> None:
    assert regeln.klassifiziere(kanaele("Log", "load", "stroke"), G) == regeln.UNBEKANNT
    assert regeln.klassifiziere([], G) == regeln.UNBEKANNT


def test_richtige_kanaele_in_falscher_gruppe_reichen_nicht() -> None:
    assert regeln.klassifiziere(kanaele("Data", "Zeit_s", "Kraft_Ist_N"), G) == regeln.UNBEKANNT


def test_stammdaten_werden_einheitlich_benannt() -> None:
    b = regeln.beschreibe(
        {"Station": "PS05", "Run": "PS05-V001", "Part": "LG-1"}, kanaele("raw", "t", "F"), G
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
    b = regeln.beschreibe({"rig": "PS03", "test_id": "PS03-V001", "specimen": "LG-2"}, k, G)
    assert b["software"] == "TestSuite"
    assert (b["wf_start"], b["wf_schritt"]) == (0.0, 0.002)


def test_jede_regel_bildet_auf_ein_bekanntes_signal_ab() -> None:
    for p in GRUNDSTOCK:
        assert set(p.kanaele.values()) <= set(regeln.SIGNALE), p.name
        assert p.pflicht <= p.kanaele.keys(), p.name
        assert p.stammdaten.keys() <= set(regeln.STAMMDATEN), p.name


def test_zeitachse_aus_den_eigenschaften_des_kraftkanals() -> None:
    k = kanaele("Data", "Force", "Displacement", wf_start_offset=0.0, wf_increment=0.002)
    kopf: dict[str, Wert] = {"rig": "P2", "order": "A-2026-018", "test_id": "P2-V001", "block": 3}
    b = regeln.beschreibe(kopf, k, G)
    assert b["software"] == "TestSuite"
    assert b["pruefstand"] == "P2"
    assert b["auftrag"] == "A-2026-018"
    assert b["lastzyklus"] == 3
    assert b["pruefling"] is None  # steht nicht im Dateikopf
    assert b["wf_schritt"] == 0.002


def test_unbekannte_datei_hat_keine_stammdaten() -> None:
    b = regeln.beschreibe({"bench": "P4"}, kanaele("Log", "load"), G)
    assert b["software"] == regeln.UNBEKANNT
    assert b["pruefstand"] is None


def test_startzeit_aus_dem_dateikopf_oder_vom_kraftkanal() -> None:
    aus_dem_kopf = regeln.beschreibe(
        {"Pruefstand": "P1", "Startzeit": "2026-03-04T08:00:00"},
        kanaele("Messung", "Zeit_s", "Kraft_Ist_N"),
        G,
    )
    vom_kanal = regeln.beschreibe(
        {"rig": "P2"},
        kanaele("Data", "Force", wf_increment=0.002, wf_start_time="2026-03-04T08:00:30+00:00"),
        G,
    )

    assert aus_dem_kopf["startzeit"] == "2026-03-04T08:00:00"
    assert vom_kanal["startzeit"] == "2026-03-04T08:00:30+00:00"


def test_ohne_zeitachse_laesst_sich_die_datei_nicht_beschreiben() -> None:
    with pytest.raises(ValueError, match="Zeitachse fehlt"):
        regeln.beschreibe({"rig": "P2"}, kanaele("Data", "Force"), G)


def test_einheiten_stehen_am_kanal() -> None:
    k = [
        *kanaele("Messung", "Zeit_s"),
        *kanaele("Messung", "Kraft_Ist_N", Einheit="kN"),
        *kanaele("Messung", "Weg_mm", Einheit="mm"),
        *kanaele("Andere", "Temp_C", Einheit="K"),
    ]

    assert regeln.einheiten(NACH_NAME["RigControl"], k) == {"kraft_ist": "kN", "weg": "mm"}
    assert regeln.einheiten(NACH_NAME["DuraLab"], kanaele("raw", "F", Einheit="kN")) == {}


# --- Ausnahmen eines Prüfstands -------------------------------------------------------


def test_eine_ausnahme_gilt_nur_an_ihrem_pruefstand() -> None:
    """P3 hat einen Kraftaufnehmer in kN, der seine Einheit nicht in die Datei schreibt,
    nennt den Weg anders und hat einen Kanal, der nicht ausgewertet wird."""
    werk = Regelwerk(
        GRUNDSTOCK,
        ausnahmen={
            ("DuraLab", "P3"): Ausnahme(
                kanaele={"s_mm": "weg"},
                ohne=frozenset({"s", "Hilfskanal"}),
                feste_einheiten={"F": "kN"},
            )
        },
    )
    datei = kanaele("raw", "t", "F", "s_mm", "Hilfskanal", "Druck")

    (dura_p3,) = (p for p in werk.fuer("P3") if p.name == "DuraLab")
    (dura_p1,) = (p for p in werk.fuer("P1") if p.name == "DuraLab")

    assert dura_p3.kanaele["s_mm"] == "weg"
    assert "s" not in dura_p3.kanaele
    assert regeln.einheiten(dura_p3, datei) == {"kraft_ist": "kN"}
    assert regeln.einheiten(dura_p1, datei) == {}
    # Was keine Regel kennt, fällt auf. Bewusst Weggelassenes nicht.
    assert regeln.nicht_zugeordnet(dura_p3, datei) == ["Druck"]
    assert regeln.nicht_zugeordnet(dura_p1, datei) == ["s_mm", "Hilfskanal", "Druck"]


def test_eine_feste_einheit_gilt_vor_der_angabe_am_kanal() -> None:
    werk = Regelwerk(
        GRUNDSTOCK,
        ausnahmen={("RigControl", "P1"): Ausnahme(feste_einheiten={"Kraft_Ist_N": "kN"})},
    )
    (rig,) = (p for p in werk.fuer("P1") if p.name == "RigControl")

    assert regeln.einheiten(rig, kanaele("Messung", "Kraft_Ist_N", Einheit="N")) == {
        "kraft_ist": "kN"
    }


def test_die_herkunft_nennt_regel_und_ausnahme() -> None:
    werk = Regelwerk(
        GRUNDSTOCK,
        ausnahmen={("DuraLab", "P3"): Ausnahme()},
        kennungen={("DuraLab", None): 7, ("DuraLab", "P3"): 12},
    )

    assert werk.herkunft("DuraLab", "P3") == (7, 12)
    assert werk.herkunft("DuraLab", "P1") == (7, None)


def test_passen_zwei_regeln_entscheidet_nicht_die_reihenfolge() -> None:
    zweite = replace(NACH_NAME["TestSuite"], name="TestSuite neu")

    with pytest.raises(ValueError, match="Mehrere Regeln passen auf die Datei: TestSuite, "):
        regeln.klassifiziere(kanaele("Data", "Force"), (*G, zweite))


def test_ohne_kraftkanal_nennt_der_fehler_den_kanal() -> None:
    ohne = kanaele("Data", "Displacement", "Temperature", wf_increment="0.002")
    regel = [replace(NACH_NAME["TestSuite"], pflicht=frozenset({"Displacement"}))]

    with pytest.raises(ValueError, match="Kraftkanal «Force» fehlt"):
        regeln.beschreibe({}, ohne, regel)
