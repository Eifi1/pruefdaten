import json
from datetime import timedelta
from pathlib import Path

import pytest

from messrechner import MORGEN, Messrechner, spaeter
from pruefdaten_agent.aufruf import zeile
from pruefdaten_agent.einstellung import lade

SCHLUESSEL = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"
DATEI = "P1-V001_0001.tdms"


def test_fertige_datei_geht_unter_pruefstand_und_datum_in_den_speicher(
    rechner: Messrechner,
) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.schreibe("P1-V001_0002.tdms.tmp", b"halb geschrieben")

    bericht = rechner.dienst.durchlauf(MORGEN)

    assert bericht.hochgeladen == [DATEI]
    assert rechner.speicher.rohdaten() == [SCHLUESSEL]  # die vorläufige Datei bleibt, wo sie ist
    assert rechner.speicher.fassungen[SCHLUESSEL] == [b"Messdaten"]


def test_was_uebergeben_ist_geht_nicht_noch_einmal_hoch(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)

    bericht = rechner.dienst.durchlauf(spaeter(minutes=1))

    assert bericht.hochgeladen == []
    assert bericht.uebergangen == []
    assert len(rechner.speicher.fassungen[SCHLUESSEL]) == 1


def test_doppelte_lieferung_wird_an_der_pruefsumme_erkannt(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.schreibe(DATEI, b"Messdaten", spaeter(hours=3))  # noch einmal geschrieben

    bericht = rechner.dienst.durchlauf(spaeter(hours=4))

    assert bericht.uebergangen == [DATEI]
    assert len(rechner.speicher.fassungen[SCHLUESSEL]) == 1
    assert rechner.dienst.durchlauf(spaeter(hours=5)).uebergangen == []  # danach ist Ruhe


def test_nachlieferung_wird_neue_fassung_unter_demselben_schluessel(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"erste Lieferung")
    rechner.dienst.durchlauf(MORGEN)
    rechner.schreibe(DATEI, b"Nachlieferung", spaeter(days=3))  # drei Tage später

    bericht = rechner.dienst.durchlauf(spaeter(days=3, hours=1))

    assert bericht.hochgeladen == [DATEI]
    assert rechner.speicher.rohdaten() == [SCHLUESSEL]  # kein zweiter Schlüssel mit neuem Datum
    assert rechner.speicher.fassungen[SCHLUESSEL] == [b"erste Lieferung", b"Nachlieferung"]


def test_ohne_quittung_wird_nie_geloescht(rechner: Messrechner) -> None:
    rechner.stelle_ein(mindestens_frei_byte=10**9)
    rechner.frei = 0  # die Platte ist voll
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)

    bericht = rechner.dienst.durchlauf(spaeter(days=365))

    assert bericht.geloescht == []
    assert rechner.lokal() == [DATEI]


def test_quittierte_datei_bleibt_bis_zur_frist(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten")

    assert rechner.dienst.durchlauf(spaeter(hours=1)).bestaetigt == [DATEI]
    assert rechner.dienst.durchlauf(spaeter(days=13)).geloescht == []
    assert rechner.lokal() == [DATEI]

    assert rechner.dienst.durchlauf(spaeter(days=14, hours=2)).geloescht == [DATEI]
    assert rechner.lokal() == []
    assert rechner.speicher.fassungen[SCHLUESSEL] == [b"Messdaten"]  # im Speicher bleibt sie


def test_bei_platzmangel_weichen_die_aeltesten_quittierten_zuerst(rechner: Messrechner) -> None:
    rechner.stelle_ein(mindestens_frei_byte=1000)
    for nummer in (1, 2, 3):
        name = f"P1-V001_000{nummer}.tdms"
        inhalt = f"Lastzyklus {nummer}".encode()
        rechner.schreibe(name, inhalt)
        rechner.dienst.durchlauf(spaeter(hours=nummer))
        if nummer != 2:  # der zweite wartet noch auf seine Quittung
            rechner.quittiere(f"rohdaten/P1/2026/03/04/{name}", inhalt)
            rechner.dienst.durchlauf(spaeter(hours=nummer, minutes=30))

    def platz() -> int:  # nach der ersten gelöschten Datei reicht der Platz wieder
        return 2000 if not (rechner.ordner / "P1-V001_0001.tdms").exists() else 500

    dienst = rechner.dienst
    dienst.freier_platz = platz
    bericht = dienst.durchlauf(spaeter(hours=5))

    assert bericht.geloescht == ["P1-V001_0001.tdms"]
    assert rechner.lokal() == ["P1-V001_0002.tdms", "P1-V001_0003.tdms"]


def test_quittung_mit_falscher_pruefsumme_zaehlt_nicht(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten", sha256="0" * 64)

    bericht = rechner.dienst.durchlauf(spaeter(days=30))

    assert bericht.bestaetigt == []
    assert rechner.lokal() == [DATEI]


def test_quittung_der_alten_fassung_erlaubt_nicht_das_loeschen_der_neuen(
    rechner: Messrechner,
) -> None:
    rechner.schreibe(DATEI, b"erste Lieferung")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"erste Lieferung")
    rechner.dienst.durchlauf(spaeter(hours=1))
    rechner.schreibe(DATEI, b"Nachlieferung", spaeter(days=1))
    rechner.dienst.durchlauf(spaeter(days=1, hours=1))

    bericht = rechner.dienst.durchlauf(spaeter(days=30))

    assert bericht.geloescht == []
    assert (rechner.ordner / DATEI).read_bytes() == b"Nachlieferung"


def test_von_hand_veraenderte_datei_wird_nicht_geloescht(rechner: Messrechner) -> None:
    pfad = rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten")
    rechner.dienst.durchlauf(spaeter(hours=1))
    rechner.stelle_ein(wartefrist=timedelta(days=999))  # der Dienst lädt sie nicht neu hoch
    pfad.write_bytes(b"veraendert")

    assert rechner.dienst.durchlauf(spaeter(days=30)).geloescht == []
    assert rechner.lokal() == [DATEI]


def test_liegen_gebliebene_vorlaeufige_datei_wird_einmal_gemeldet(rechner: Messrechner) -> None:
    rechner.schreibe("P1-V001_0003.tdms.tmp", b"abgebrochen")

    assert rechner.dienst.durchlauf(spaeter(hours=23)).gemeldet == []
    assert rechner.dienst.durchlauf(spaeter(hours=25)).gemeldet == ["P1-V001_0003.tdms.tmp"]
    assert rechner.dienst.durchlauf(spaeter(hours=26)).gemeldet == []

    roh = rechner.speicher.lies("meldungen/P1/P1-V001_0003.tdms.tmp.json")
    assert roh is not None
    meldung = json.loads(roh)
    assert meldung["art"] == "liegen_geblieben"
    assert meldung["groesse_byte"] == len(b"abgebrochen")
    assert rechner.speicher.rohdaten() == []  # hochgeladen wird sie nicht
    assert rechner.lokal() == ["P1-V001_0003.tdms.tmp"]  # und nicht gelöscht


def entscheide(rechner: Messrechner, datei: str, entscheid: str) -> None:
    """Was die Schnittstelle ablegt, wenn das Labor entschieden hat."""
    inhalt = json.dumps({"entscheid": entscheid, "wer": "Paul Prüfer"}).encode()
    rechner.speicher.schreibe(f"entscheide/P1/{datei}.json", inhalt)


def test_als_abgebrochen_uebergeben(rechner: Messrechner) -> None:
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"halber Lauf")
    rechner.dienst.durchlauf(spaeter(hours=25))  # meldet die Datei

    entscheide(rechner, abgebrochen, "uebergeben")
    bericht = rechner.dienst.durchlauf(spaeter(hours=26))

    assert bericht.entschieden == {abgebrochen: "uebergeben"}
    # Unter dem endgültigen Namen, gekennzeichnet, damit die Plattform keine Kennwerte rechnet
    ziel = "rohdaten/P1/2026/03/04/P1-V001_0003.tdms"
    assert rechner.speicher.rohdaten() == [ziel]
    assert rechner.speicher.merkmale[ziel] == {"abgebrochen": "ja"}
    assert rechner.lokal() == [abgebrochen]  # lokal bleibt sie bis Quittung und Frist
    meldung = json.loads(rechner.speicher.lies(f"meldungen/P1/{abgebrochen}.json") or b"{}")
    assert (meldung["erledigt"], meldung["entscheid"], meldung["entschieden_von"]) == (
        True,
        "uebergeben",
        "Paul Prüfer",
    )
    assert meldung["gemeldet_am"] == spaeter(hours=25).isoformat()  # die Meldung bleibt dieselbe

    # Nicht noch einmal, und danach wie jede übergebene Datei
    assert rechner.dienst.durchlauf(spaeter(hours=27)).entschieden == {}
    assert len(rechner.speicher.fassungen[ziel]) == 1
    rechner.quittiere(ziel, b"halber Lauf")
    assert rechner.dienst.durchlauf(spaeter(hours=28)).bestaetigt == [abgebrochen]
    assert rechner.dienst.durchlauf(spaeter(days=20)).geloescht == [abgebrochen]
    assert rechner.lokal() == []


def test_verwerfen_loescht_die_abgebrochene_datei(rechner: Messrechner) -> None:
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"halber Lauf")
    rechner.dienst.durchlauf(spaeter(hours=25))

    entscheide(rechner, abgebrochen, "verwerfen")
    bericht = rechner.dienst.durchlauf(spaeter(hours=26))

    assert bericht.entschieden == {abgebrochen: "verwerfen"}
    assert rechner.lokal() == []
    assert rechner.speicher.rohdaten() == []
    meldung = json.loads(rechner.speicher.lies(f"meldungen/P1/{abgebrochen}.json") or b"{}")
    assert (meldung["erledigt"], meldung["entscheid"]) == (True, "verwerfen")


def test_entscheid_gilt_nicht_fuer_einen_lauf_der_weiterschreibt(rechner: Messrechner) -> None:
    """Die Datei wurde gemeldet, danach hat das Messprogramm doch weitergeschrieben."""
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"halber Lauf")
    rechner.dienst.durchlauf(spaeter(hours=25))
    entscheide(rechner, abgebrochen, "verwerfen")

    rechner.schreibe(abgebrochen, b"halber Lauf und mehr", wann=spaeter(hours=25, minutes=30))
    bericht = rechner.dienst.durchlauf(spaeter(hours=26))

    assert bericht.entschieden == {}
    assert rechner.lokal() == [abgebrochen]


def test_unbekannter_entscheid_tut_nichts(rechner: Messrechner) -> None:
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"halber Lauf")
    rechner.dienst.durchlauf(spaeter(hours=25))

    entscheide(rechner, abgebrochen, "irgendwas")

    assert rechner.dienst.durchlauf(spaeter(hours=26)).entschieden == {}
    assert rechner.lokal() == [abgebrochen]


def test_lebenszeichen_bei_jedem_durchlauf(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)

    roh = rechner.speicher.lies("lebenszeichen/P1.json")
    assert roh is not None
    zeichen = json.loads(roh)
    assert zeichen["zeit"] == MORGEN.isoformat()
    assert zeichen["wartet_auf_quittung"] == 1


def test_nach_einem_unterbruch_versucht_es_der_naechste_durchlauf_wieder(
    rechner: Messrechner,
) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.schreibe("P1-V001_0009.tdms.tmp", b"alt", spaeter(days=-2))
    rechner.speicher.gestoert = True

    bericht = rechner.dienst.durchlauf(MORGEN)

    assert bericht.hochgeladen == []
    assert sorted(bericht.fehler) == [DATEI, "P1-V001_0009.tdms.tmp"]
    assert "Speicher nicht erreichbar" in zeile(bericht)
    assert rechner.lokal() == [DATEI, "P1-V001_0009.tdms.tmp"]

    rechner.speicher.gestoert = False
    bericht = rechner.dienst.durchlauf(spaeter(minutes=1))
    assert bericht.hochgeladen == [DATEI]
    assert bericht.gemeldet == ["P1-V001_0009.tdms.tmp"]
    assert bericht.fehler == {}


def test_unterbruch_beim_abholen_der_quittung(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten")
    rechner.speicher.gestoert = True

    bericht = rechner.dienst.durchlauf(spaeter(days=30))

    assert bericht.bestaetigt == []
    assert bericht.geloescht == []
    assert list(bericht.fehler) == [DATEI]


def test_ohne_vorlaeufigen_namen_gilt_die_wartefrist(rechner: Messrechner) -> None:
    """Ausweichweg für ein Messprogramm, das direkt unter dem endgültigen Namen schreibt."""
    rechner.stelle_ein(wartefrist=timedelta(minutes=2))
    rechner.schreibe(DATEI, b"waechst noch", MORGEN)

    assert rechner.dienst.durchlauf(spaeter(minutes=1)).hochgeladen == []
    assert rechner.dienst.durchlauf(spaeter(minutes=3)).hochgeladen == [DATEI]


def test_geloeschte_datei_taucht_mit_gleichem_inhalt_wieder_auf(rechner: Messrechner) -> None:
    rechner.schreibe(DATEI, b"Messdaten")
    rechner.dienst.durchlauf(MORGEN)
    rechner.quittiere(SCHLUESSEL, b"Messdaten")
    rechner.dienst.durchlauf(spaeter(hours=1))
    rechner.dienst.durchlauf(spaeter(days=15))
    assert rechner.lokal() == []

    rechner.schreibe(DATEI, b"Messdaten", spaeter(days=16))
    bericht = rechner.dienst.durchlauf(spaeter(days=16, hours=1))

    assert bericht.uebergangen == [DATEI]
    assert bericht.geloescht == [DATEI]  # sie ist längst quittiert
    assert len(rechner.speicher.fassungen[SCHLUESSEL]) == 1


def test_einstellung_aus_der_beispieldatei() -> None:
    e = lade(Path(__file__).parent.parent / "uebergabe.beispiel.toml")

    assert e.pruefstand == "P1"
    assert e.aufbewahrung == timedelta(days=14)
    assert e.frist_vorlaeufig == timedelta(hours=24)
    assert e.wartefrist is None
    assert e.mindestens_frei_byte == 0


def test_einstellung_mit_wartefrist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pruefdaten_agent.einstellung import zugang

    datei = tmp_path / "uebergabe.toml"
    datei.write_text(
        'pruefstand = "P9"\nordner = "o"\njournal = "j"\nendpunkt = "e"\nbucket = "b"\n'
        "wartefrist_s = 120\nmindestens_frei_gb = 2.5\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SPEICHER_ZUGANG", "wer")
    monkeypatch.setenv("SPEICHER_GEHEIMNIS", "womit")

    e = lade(datei)

    assert e.wartefrist == timedelta(seconds=120)
    assert e.mindestens_frei_byte == 2_500_000_000
    assert zugang() == ("wer", "womit")
