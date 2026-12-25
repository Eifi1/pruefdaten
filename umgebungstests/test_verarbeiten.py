"""Klassifizieren und Auswerten: von der verbuchten Datei bis zum Kennwert in der Datenbank."""

import json
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
from sqlalchemy import func, select, text, update
from umgebungstests.hilfen import Hochladen, Sitzungen, datei, ereignisse

from pruefdaten_datenbank.modelle import (
    DimVersuch,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKollektiv,
    Fassung,
    Pruefstand,
    Rechenvorschrift,
    Untersuchung,
    Versuch,
)
from pruefdaten_fachlogik import VERSION, herkunft
from pruefdaten_plattform import kennwerte, schluessel_vorschau
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.regelwerk import lade_regelwerk
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import UEBERHOLT, offene, verarbeite, verarbeite_alle
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.modell import Dauerlauf
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

P1, P2, P3, *_ = dauerlaeufe(gesamt=20)


def schluessel(d: Dauerlauf, nr: int) -> str:
    return f"rohdaten/{d.pruefstand}/2026/03/04/{d.versuch}_{nr:04d}.tdms"


@pytest.fixture
def liefere(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> Any:
    """Schreibt einen Lastzyklus, legt ihn ab und verbucht ihn. Gibt die Nummer der Datei zurück."""

    def liefern(d: Dauerlauf, nr: int, *, unter: str | None = None, **wie: Any) -> int:
        variante = wie.pop("variante", 0)
        pfad = schreibe_lastzyklus(
            d, nr, tmp_path / d.pruefstand, zufall(1, d, nr, variante), **wie
        )
        ziel = unter or schluessel(d, nr)
        lade_hoch(pfad, ziel)
        nummer = verbuche(sitzungen, speicher, ziel).datei_id
        assert nummer is not None
        return nummer

    return liefern


def sicht(sitzungen: Sitzungen, abfrage: str, **werte: Any) -> list[Any]:
    with sitzungen() as sitzung:
        return list(sitzung.execute(text(abfrage), werte).all())


def zeilen(sitzungen: Sitzungen, tabelle: Any) -> int:
    with sitzungen() as sitzung:
        return sitzung.scalars(select(func.count()).select_from(tabelle)).one()


@pytest.mark.parametrize("d", [P1, P2, P3], ids=lambda d: d.programm)
def test_jedes_messprogramm_ergibt_dieselben_kennwerte(
    d: Dauerlauf,
    sitzungen: Sitzungen,
    speicher: S3Speicher,
    s3: S3Client,
    bucket: str,
    liefere: Any,
) -> None:
    nummer = liefere(d, 2)

    assert verarbeite(sitzungen, speicher, nummer) == "geprueft"

    gebucht = datei(sitzungen, schluessel(d, 2))
    assert (gebucht.status, gebucht.lastzyklus, gebucht.quarantaene_grund) == ("geprueft", 2, None)
    assert gebucht.startzeit == d.beginn(2).replace(tzinfo=UTC)
    with sitzungen() as sitzung:
        assert sitzung.get_one(Pruefstand, gebucht.pruefstand_id).messprogramm == d.programm
        versuch = sitzung.get_one(Versuch, gebucht.versuch_id)
        assert (versuch.name, versuch.auftrag, versuch.projekt, versuch.pruefling) == (
            d.versuch,
            d.auftrag,
            d.projekt,
            d.pruefling,
        )
    assert ereignisse(sitzungen)[-1] == (
        "eingegangen",
        "geprueft",
        f"Kennwerte mit Version {VERSION}",
    )

    gib_frei(sitzungen, VERSION, "Test")
    kennwerte = {
        (z.signal, z.kennwert): (z.wert, z.einheit)
        for z in sicht(sitzungen, "SELECT * FROM kennwerte.sicht_kennwerte")
    }
    # Gleiche Namen und Einheiten, egal wie das Messprogramm seine Kanäle nennt
    assert kennwerte["kraft_soll", "maximum"] == (pytest.approx(d.lastamplitude_n, rel=0.01), "N")
    assert kennwerte["kraft_ist", "hauptfrequenz"] == (pytest.approx(d.frequenz_hz), "Hz")
    assert kennwerte["temperatur", "mittelwert"][1] == "°C"
    assert ("leistung", "maximum") in kennwerte or d.programm == "DuraLab"  # ohne Geschwindigkeit
    (regelguete,) = sicht(sitzungen, "SELECT * FROM kennwerte.sicht_regelguete")
    assert (regelguete.regelkreis, regelguete.einheit) == ("kraft", "N")
    assert 0.99 < regelguete.r2 <= 1.0
    with sitzungen() as sitzung:
        fakt = sitzung.scalars(select(FaktKennwertDatei)).one()
    assert fakt.dauer_s == pytest.approx(d.dauer_s)
    assert fakt.anzahl_schwingspiele == round(d.dauer_s * d.frequenz_hz)
    kollektiv = sicht(
        sitzungen,
        "SELECT sum(anzahl_schwingspiele) AS summe, max(schwingbreite) AS breite "
        "FROM kennwerte.sicht_kollektiv WHERE signal = 'kraft_ist'",
    )[0]
    assert kollektiv.summe == fakt.anzahl_schwingspiele
    assert kollektiv.breite == pytest.approx(2 * d.lastamplitude_n, abs=1000)  # eine Klassenbreite

    vorschau = json.loads(
        s3.get_object(Bucket=bucket, Key=schluessel_vorschau(schluessel(d, 2), 1))["Body"].read()
    )
    assert max(vorschau["kanaele"]["kraft_soll"]["maximum"]) == pytest.approx(
        d.lastamplitude_n, rel=0.01
    )
    assert len(vorschau["kanaele"]["kraft_ist"]["minimum"]) <= 2000


def test_ohne_freigabe_sieht_das_labor_nichts(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    verarbeite(sitzungen, speicher, liefere(P1, 1))

    assert zeilen(sitzungen, FaktKennwertKanal) > 0
    assert sicht(sitzungen, "SELECT * FROM kennwerte.sicht_kennwerte") == []


def test_fehlender_kanal_laesst_nur_seine_kennwerte_weg(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P3, 3, ohne=frozenset({"temperatur"}))

    assert verarbeite(sitzungen, speicher, nummer) == "geprueft"

    gib_frei(sitzungen, VERSION, "Test")
    signale = {z.signal for z in sicht(sitzungen, "SELECT signal FROM kennwerte.sicht_kennwerte")}
    assert signale == {"kraft_soll", "kraft_ist", "weg"}


def test_noch_einmal_verarbeiten_aendert_nichts(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P1, 1)
    verarbeite(sitzungen, speicher, nummer)
    vorher = (zeilen(sitzungen, FaktKennwertKanal), zeilen(sitzungen, FaktKollektiv))

    assert verarbeite(sitzungen, speicher, nummer) == "geprueft"

    assert (zeilen(sitzungen, FaktKennwertKanal), zeilen(sitzungen, FaktKollektiv)) == vorher
    assert [e[1] for e in ereignisse(sitzungen)] == ["eingegangen", "geprueft"]
    assert offene(sitzungen) == []


# --- Quarantäne --------------------------------------------------------------------------


def test_fremdes_messprogramm_geht_in_die_quarantaene(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    import numpy as np

    ziel = "rohdaten/P4/2026/03/04/log_0001.tdms"
    lade_hoch(schreibe_fremd(tmp_path / "P4", np.random.default_rng(4)), ziel)
    nummer = verbuche(sitzungen, speicher, ziel).datei_id
    assert nummer is not None

    lauf = verarbeite_alle(sitzungen, speicher, offene(sitzungen))

    grund = "Keine Regel passt auf die Datei (Gruppen: Log)"
    assert lauf.quarantaene == {nummer: grund}
    gebucht = datei(sitzungen, ziel)
    assert (gebucht.status, gebucht.quarantaene_grund, gebucht.versuch_id) == (
        "quarantaene",
        grund,
        None,
    )
    assert ereignisse(sitzungen)[-1] == ("eingegangen", "quarantaene", grund)
    assert zeilen(sitzungen, FaktKennwertKanal) == 0
    assert offene(sitzungen) == []
    assert offene(sitzungen, auch_quarantaene=True) == [nummer]


def test_datei_unter_dem_falschen_pruefstand(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    ziel = "rohdaten/P2/2026/03/04/P1-V001_0001.tdms"
    nummer = liefere(P1, 1, unter=ziel)

    assert verarbeite(sitzungen, speicher, nummer) == "quarantaene"

    assert datei(sitzungen, ziel).quarantaene_grund == (
        "Prüfstand im Schlüssel (P2) und im Dateikopf (P1) stimmen nicht überein"
    )
    assert zeilen(sitzungen, Versuch) == 0


def test_schluessel_ohne_pruefstand(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P1, 1, unter="rohdaten/P1-V001_0001.tdms")

    assert verarbeite(sitzungen, speicher, nummer) == "quarantaene"

    grund = datei(sitzungen, "rohdaten/P1-V001_0001.tdms").quarantaene_grund
    assert grund is not None
    assert grund.startswith("Der Schlüssel hat nicht den Aufbau")


# --- Nachlieferung -----------------------------------------------------------------------


def test_nachlieferung_ersetzt_die_kennwerte_der_alten_fassung(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P2, 1)
    verarbeite(sitzungen, speicher, nummer)
    gib_frei(sitzungen, VERSION, "Test")
    abfrage = (
        "SELECT wert, fassung FROM kennwerte.sicht_kennwerte "
        "WHERE signal = 'kraft_ist' AND kennwert = 'maximum'"
    )
    (alt,) = sicht(sitzungen, abfrage)

    assert liefere(P2, 1, variante=1) == nummer  # dieselbe Datei, neue Fassung

    assert datei(sitzungen, schluessel(P2, 1)).status == "eingegangen"
    # Die alten Kennwerte gelten nicht mehr, die neuen gibt es noch nicht
    assert sicht(sitzungen, abfrage) == []

    assert verarbeite(sitzungen, speicher, nummer) == "geprueft"

    (neu,) = sicht(sitzungen, abfrage)
    assert (alt.fassung, neu.fassung) == (1, 2)
    assert neu.wert != alt.wert
    with sitzungen() as sitzung:  # die Kennwerte der alten Fassung bleiben in der Tabelle
        assert set(sitzung.scalars(select(FaktKennwertDatei.fassung))) == {1, 2}
    assert [e[2] for e in ereignisse(sitzungen)][2] == "Nachlieferung: Fassung 2 ersetzt Fassung 1"


class MitNachlieferung(S3Speicher):
    """Während die Plattform die Datei holt, trifft eine Nachlieferung ein."""

    nachlieferung: Any = None

    def hole(self, schluessel: str, kennung: str, ziel: Path) -> None:
        super().hole(schluessel, kennung, ziel)
        if self.nachlieferung is not None:
            nachlieferung, self.nachlieferung = self.nachlieferung, None
            nachlieferung()


def test_nachlieferung_waehrend_der_auswertung_verwirft_das_ergebnis(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, liefere: Any
) -> None:
    nummer = liefere(P1, 1)
    langsam = MitNachlieferung(speicher.s3.meta.endpoint_url, bucket, "unbenutzt", "unbenutzt")
    langsam.s3 = speicher.s3
    langsam.nachlieferung = lambda: liefere(P1, 1, variante=1)

    assert verarbeite(sitzungen, langsam, nummer) == UEBERHOLT

    assert datei(sitzungen, schluessel(P1, 1)).status == "eingegangen"
    assert zeilen(sitzungen, FaktKennwertDatei) == 0
    assert offene(sitzungen) == [nummer]

    assert verarbeite(sitzungen, langsam, nummer) == "geprueft"
    with sitzungen() as sitzung:
        assert sitzung.scalars(select(FaktKennwertDatei.fassung)).one() == 2


# --- Stammdaten und Störungen ------------------------------------------------------------


def test_in_der_datenbank_gepflegter_auftrag_bleibt(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    """Auftrag und Projekt lassen sich in der Buchführung korrigieren, ohne Dateien anzufassen."""
    verarbeite(sitzungen, speicher, liefere(P1, 1))
    with sitzungen.begin() as sitzung:
        sitzung.execute(update(Versuch).values(auftrag="A-2026-099"))

    verarbeite(sitzungen, speicher, liefere(P1, 2))

    with sitzungen() as sitzung:
        assert sitzung.scalars(select(Versuch.auftrag)).one() == "A-2026-099"
        # Die Dimension wird überschrieben und nicht historisiert
        assert sitzung.scalars(select(DimVersuch.auftrag)).one() == "A-2026-099"


class Gestoert(S3Speicher):
    def hole(self, schluessel: str, kennung: str, ziel: Path) -> None:
        raise ConnectionError("Speicher nicht erreichbar")


def test_technischer_fehler_laesst_die_datei_wartend(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, liefere: Any
) -> None:
    erste, zweite = liefere(P1, 1), liefere(P1, 2)
    gestoert = Gestoert(speicher.s3.meta.endpoint_url, bucket, "unbenutzt", "unbenutzt")

    lauf = verarbeite_alle(sitzungen, gestoert, offene(sitzungen))

    assert lauf.fehler == {
        erste: "ConnectionError: Speicher nicht erreichbar",
        zweite: "ConnectionError: Speicher nicht erreichbar",
    }
    assert offene(sitzungen) == [erste, zweite]  # nicht in Quarantäne: Der nächste Lauf versucht es

    assert verarbeite_alle(sitzungen, speicher, offene(sitzungen)).geprueft == [erste, zweite]


# --- Jeder Lauf steht in buch.untersuchung ------------------------------------------------


def laeufe(sitzungen: Sitzungen, datei_id: int) -> list[Untersuchung]:
    with sitzungen() as sitzung:
        return list(
            sitzung.scalars(
                select(Untersuchung)
                .where(Untersuchung.datei_id == datei_id)
                .order_by(Untersuchung.id)
            )
        )


def test_ein_gelungener_lauf_traegt_jeden_schritt(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P1, 1)

    verarbeite(sitzungen, speicher, nummer)

    (lauf,) = laeufe(sitzungen, nummer)
    assert (lauf.fassung, lauf.version, lauf.ergebnis, lauf.schritt) == (
        1,
        VERSION,
        "geprueft",
        None,
    )
    zeiten = [
        lauf.begonnen_am,
        lauf.geladen_am,
        lauf.erkannt_am,
        lauf.vereinheitlicht_am,
        lauf.gerechnet_am,
        lauf.beendet_am,
    ]
    assert all(zeiten)
    assert zeiten == sorted(zeiten)  # type: ignore[type-var]


def test_ein_lauf_in_die_quarantaene_nennt_den_schritt(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(P1, 1, unter="rohdaten/P7/2026/03/04/P1-V001_0001.tdms")

    verarbeite(sitzungen, speicher, nummer)

    (lauf,) = laeufe(sitzungen, nummer)
    assert (lauf.ergebnis, lauf.schritt, lauf.erkannt_am) == ("quarantaene", "erkennen", None)
    assert lauf.grund is not None
    assert lauf.grund.startswith("Prüfstand im Schlüssel (P7)")


def test_ein_technischer_fehler_nennt_den_schritt(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, liefere: Any
) -> None:
    nummer = liefere(P1, 1)
    gestoert = Gestoert(speicher.s3.meta.endpoint_url, bucket, "unbenutzt", "unbenutzt")

    verarbeite_alle(sitzungen, gestoert, [nummer])
    verarbeite_alle(sitzungen, speicher, [nummer])

    fehler, gelungen = laeufe(sitzungen, nummer)
    assert (fehler.ergebnis, fehler.schritt, fehler.geladen_am) == ("fehler", "laden", None)
    assert fehler.grund == "ConnectionError: Speicher nicht erreichbar"
    assert fehler.beendet_am is not None
    assert gelungen.ergebnis == "geprueft"


def test_ein_ueberholter_lauf_steht_mit_seinem_ergebnis(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, liefere: Any
) -> None:
    nummer = liefere(P1, 1)
    langsam = MitNachlieferung(speicher.s3.meta.endpoint_url, bucket, "unbenutzt", "unbenutzt")
    langsam.s3 = speicher.s3
    langsam.nachlieferung = lambda: liefere(P1, 1, variante=1)

    verarbeite(sitzungen, langsam, nummer)
    verarbeite(sitzungen, langsam, nummer)

    assert [(lauf.fassung, lauf.ergebnis) for lauf in laeufe(sitzungen, nummer)] == [
        (1, "ueberholt"),
        (2, "geprueft"),
    ]


def test_geaenderte_fachlogik_unter_alter_version_rechnet_nicht(
    sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Je Version genau ein Quelltext: Sonst zeigte die Oberfläche nicht, was gerechnet hat."""
    erste, zweite = liefere(P1, 1), liefere(P1, 2)
    assert verarbeite_alle(sitzungen, speicher, [erste]).geprueft == [erste]
    with sitzungen() as sitzung:
        abgelegt = sitzung.get(Rechenvorschrift, VERSION)
        assert abgelegt is not None
        assert abgelegt.quelltext == herkunft.quelltext()
    geaendert = {**herkunft.quelltext(), "spektrum.py": "# geändert, Version nicht\n"}
    monkeypatch.setattr(kennwerte, "quelltext", lambda: geaendert)

    lauf = verarbeite_alle(sitzungen, speicher, [zweite])

    assert lauf.fehler[zweite].startswith("AndererQuelltext: Die Fachlogik hat sich geändert")
    assert offene(sitzungen) == [zweite]
    with sitzungen() as sitzung:
        danach = sitzung.get(Rechenvorschrift, VERSION)
        assert danach is not None
        assert danach.quelltext == herkunft.quelltext()  # der abgelegte bleibt


def test_jeder_lauf_nennt_seine_regel_und_die_fassung_ihren_aufbau(
    sitzungen: Sitzungen, speicher: S3Speicher, lade_hoch: Hochladen, liefere: Any, tmp_path: Path
) -> None:
    gut = liefere(P1, 1)
    ziel = "rohdaten/P1/2026/03/04/log_0001.tdms"
    lade_hoch(schreibe_fremd(tmp_path / "fremd", np.random.default_rng(1)), ziel)
    fremd = verbuche(sitzungen, speicher, ziel).datei_id
    assert fremd is not None

    verarbeite_alle(sitzungen, speicher, [gut, fremd])

    with sitzungen() as sitzung:
        werk = lade_regelwerk(sitzung)
        (lauf_gut,) = laeufe(sitzungen, gut)
        (lauf_fremd,) = laeufe(sitzungen, fremd)
        aufbau = {
            f.datei_id: f.aufbau
            for f in sitzung.scalars(select(Fassung).where(Fassung.datei_id.in_([gut, fremd])))
        }
    assert (lauf_gut.regel_id, lauf_gut.ausnahme_id) == werk.herkunft(P1.programm, "P1")
    assert lauf_gut.regel_id is not None
    assert (lauf_fremd.ergebnis, lauf_fremd.regel_id) == ("quarantaene", None)
    # Auch die Datei in der Quarantäne ist beschrieben: Eine neue Regel lässt sich an ihr prüfen
    for datei_id in (gut, fremd):
        eintrag = aufbau[datei_id]
        assert eintrag is not None
        assert eintrag["kanaele"]
        assert "eigenschaften" in eintrag
