"""Liegen gebliebene Messungen: melden, und ausführen, was das Labor entscheidet."""

import json

import pytest

from messrechner import Messrechner, spaeter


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
    """Was die Schnittstelle ablegt, wenn das Labor zur Meldung entschieden hat."""
    gemeldet = json.loads(rechner.speicher.lies(f"meldungen/P1/{datei}.json") or b"{}")
    inhalt = json.dumps(
        {
            "entscheid": entscheid,
            "wer": "Paul Prüfer",
            "letzte_aenderung": gemeldet["letzte_aenderung"],
        }
    ).encode()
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
    assert rechner.speicher.merkmale[ziel]["abgebrochen"] == "ja"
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


@pytest.mark.parametrize("zuerst", ["verwerfen", "uebergeben"])
def test_ein_alter_entscheid_gilt_nicht_fuer_die_naechste_abgebrochene_messung(
    rechner: Messrechner, zuerst: str
) -> None:
    """Dieselbe Messung bricht noch einmal ab: Unter dem Namen liegt eine Datei, über die noch
    niemand entschieden hat."""
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"erster Versuch")
    rechner.dienst.durchlauf(spaeter(hours=25))
    entscheide(rechner, abgebrochen, zuerst)
    rechner.dienst.durchlauf(spaeter(hours=26))

    rechner.schreibe(abgebrochen, b"zweiter Versuch", wann=spaeter(hours=30))
    bericht = rechner.dienst.durchlauf(spaeter(hours=55))

    assert bericht.gemeldet == [abgebrochen]
    assert bericht.entschieden == {}
    assert rechner.lokal() == [abgebrochen]

    # Der neue Entscheid gilt dann, und eine Übergabe wird zur nächsten Fassung
    entscheide(rechner, abgebrochen, "uebergeben")
    assert rechner.dienst.durchlauf(spaeter(hours=56)).entschieden == {abgebrochen: "uebergeben"}
    (ziel,) = rechner.speicher.rohdaten()
    assert rechner.speicher.fassungen[ziel][-1] == b"zweiter Versuch"


def test_ein_entscheid_ohne_angabe_zur_datei_gilt_nicht(rechner: Messrechner) -> None:
    abgebrochen = "P1-V001_0003.tdms.tmp"
    rechner.schreibe(abgebrochen, b"halber Lauf")
    rechner.dienst.durchlauf(spaeter(hours=25))
    rechner.speicher.schreibe(f"entscheide/P1/{abgebrochen}.json", b'{"entscheid": "verwerfen"}')

    assert rechner.dienst.durchlauf(spaeter(hours=26)).entschieden == {}
    assert rechner.lokal() == [abgebrochen]
