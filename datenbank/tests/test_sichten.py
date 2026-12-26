"""Die Sicht für das Labor zeigt nur die gültige Fassung in der zuletzt freigegebenen Version."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_datenbank.modelle import (
    DimKanal,
    DimKennwertart,
    DimKlasse,
    DimMessdatei,
    DimPruefstand,
    DimVersuch,
    FaktKennwertDatei,
    FaktKennwertKanal,
    FaktKennwertZusatz,
    FaktKollektiv,
    Rechenvorschrift,
)


class Stand:
    """Ein Prüfstand mit einem Versuch, einer Messdatei und einem Kanal."""

    def __init__(self, sitzung: Session, gueltige_fassung: int) -> None:
        self.sitzung = sitzung
        self.pruefstand = DimPruefstand(buch_id=1, name="P1", messprogramm="RigControl")
        self.versuch = DimVersuch(buch_id=1, name="P1-V001", auftrag="A-2026-017")
        self.messdatei = DimMessdatei(
            buch_id=1,
            schluessel="rohdaten/P1/2026/03/04/P1-V001_0002.tdms",
            lastzyklus=2,
            gueltige_fassung=gueltige_fassung,
        )
        self.kanal = DimKanal(signal="kraft_ist", messgroesse="Kraft", einheit="N", rolle="ist")
        self.frequenz = DimKennwertart(name="hauptfrequenz", einheit="Hz")
        self.spanne = DimKennwertart(name="spanne")  # Einheit wie der Kanal
        sitzung.add_all(
            [
                self.pruefstand,
                self.versuch,
                self.messdatei,
                self.kanal,
                self.frequenz,
                self.spanne,
                Rechenvorschrift(version="1.0.0", freigegeben_am=datetime(2026, 1, 10, tzinfo=UTC)),
                Rechenvorschrift(version="1.1.0", freigegeben_am=datetime(2026, 2, 20, tzinfo=UTC)),
                Rechenvorschrift(version="2.0.0"),  # noch nicht freigegeben
            ]
        )
        sitzung.flush()

    def schluessel(self, fassung: int, version: str) -> dict[str, int | str]:
        return {
            "messdatei_key": self.messdatei.messdatei_key,
            "kanal_key": self.kanal.kanal_key,
            "fassung": fassung,
            "version": version,
            "pruefstand_key": self.pruefstand.pruefstand_key,
            "versuch_key": self.versuch.versuch_key,
            "datum_key": 20260304,
        }

    def grundkennwerte(self, fassung: int, version: str, maximum: float) -> None:
        self.gerechnet(fassung, version)
        self.sitzung.add(
            FaktKennwertKanal(
                **self.schluessel(fassung, version),
                minimum=-maximum,
                maximum=maximum,
                mittelwert=0.0,
                anzahl_werte=20_000,
            )
        )
        self.sitzung.flush()

    def zusatz(self, fassung: int, version: str, art: DimKennwertart, wert: float) -> None:
        self.sitzung.add(
            FaktKennwertZusatz(
                **self.schluessel(fassung, version),
                kennwertart_key=art.kennwertart_key,
                wert=wert,
            )
        )
        self.sitzung.flush()

    def gerechnet(self, fassung: int, version: str) -> None:
        """Der Satz je Messdatei. Mit ihm gilt die Datei als mit dieser Version gerechnet."""
        schluessel = self.schluessel(fassung, version)
        del schluessel["kanal_key"]
        self.sitzung.add(FaktKennwertDatei(**schluessel, dauer_s=20.0, abtastrate_hz=1000.0))
        self.sitzung.flush()

    def sicht(self) -> dict[str, tuple[float, str, int, str]]:
        zeilen = self.sitzung.execute(
            text(
                "SELECT kennwert, wert, einheit, fassung, version, pruefstand, auftrag, lastzyklus "
                "FROM kennwerte.sicht_kennwerte"
            )
        ).all()
        assert all(tuple(z[5:]) == ("P1", "A-2026-017", 2) for z in zeilen)
        assert len({z[0] for z in zeilen}) == len(zeilen)  # jeder Kennwert genau einmal
        return {z[0]: (z[1], z[2], z[3], z[4]) for z in zeilen}


def test_gezeigt_wird_die_gueltige_fassung_in_der_zuletzt_freigegebenen_version(
    datenbank: Engine,
) -> None:
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=2)
        stand.grundkennwerte(fassung=1, version="1.0.0", maximum=5900.0)  # alte Lieferung
        stand.grundkennwerte(fassung=2, version="1.0.0", maximum=6000.0)  # alte Vorschrift
        stand.grundkennwerte(fassung=2, version="1.1.0", maximum=6010.0)
        stand.grundkennwerte(fassung=2, version="2.0.0", maximum=7777.0)  # nicht freigegeben

        assert stand.sicht() == {
            "minimum": (-6010.0, "N", 2, "1.1.0"),
            "maximum": (6010.0, "N", 2, "1.1.0"),
            "mittelwert": (0.0, "N", 2, "1.1.0"),
        }


def test_breit_und_schmal_stehen_in_einer_sicht(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=1)
        stand.grundkennwerte(fassung=1, version="1.1.0", maximum=6000.0)
        stand.zusatz(fassung=1, version="1.1.0", art=stand.frequenz, wert=2.0)
        stand.zusatz(fassung=1, version="1.1.0", art=stand.spanne, wert=12_000.0)

        sicht = stand.sicht()

    assert sicht["maximum"] == (6000.0, "N", 1, "1.1.0")
    assert sicht["hauptfrequenz"] == (2.0, "Hz", 1, "1.1.0")  # eigene Einheit
    assert sicht["spanne"] == (12_000.0, "N", 1, "1.1.0")  # Einheit des Kanals


def test_alle_kennwerte_einer_datei_stammen_aus_einer_version(datenbank: Engine) -> None:
    """Was die neue Version nicht mehr hat, bleibt nicht in der alten stehen. Vor ihrer
    Freigabe und ohne Rechnung mit ihr gilt die alte."""
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=1)
        stand.grundkennwerte(fassung=1, version="1.0.0", maximum=5900.0)
        stand.zusatz(fassung=1, version="1.0.0", art=stand.frequenz, wert=2.0)
        vorher = stand.sicht()
        stand.grundkennwerte(fassung=1, version="1.1.0", maximum=6000.0)
        stand.grundkennwerte(fassung=1, version="2.0.0", maximum=7777.0)  # nicht freigegeben

        nachher = stand.sicht()

    assert vorher["hauptfrequenz"] == (2.0, "Hz", 1, "1.0.0")
    assert "hauptfrequenz" not in nachher
    assert {wert[3] for wert in nachher.values()} == {"1.1.0"}


def test_nach_einer_nachlieferung_zeigt_die_sicht_nichts_veraltetes(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=2)  # Fassung 2 ist da, aber noch nicht ausgewertet
        stand.grundkennwerte(fassung=1, version="1.1.0", maximum=5900.0)

        assert stand.sicht() == {}


def test_kennwerte_brauchen_eine_eingetragene_rechenvorschrift(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=1)
        with pytest.raises(IntegrityError, match="rechenvorschrift"):
            stand.grundkennwerte(fassung=1, version="9.9.9", maximum=1.0)


def test_kollektiv_zeigt_von_und_nach_mit_schwingbreite_mittelwert_und_richtung(
    datenbank: Engine,
) -> None:
    with Session(datenbank) as sitzung:
        stand = Stand(sitzung, gueltige_fassung=1)
        unten = DimKlasse(
            messgroesse="Kraft",
            grenzen_fassung=1,
            nummer=6,
            untergrenze=-4500.0,
            obergrenze=-3500.0,
            einheit="N",
        )
        oben = DimKlasse(
            messgroesse="Kraft",
            grenzen_fassung=1,
            nummer=16,
            untergrenze=5500.0,
            obergrenze=6500.0,
            einheit="N",
        )
        sitzung.add_all([unten, oben])
        sitzung.flush()
        zeilen = [
            ("1.0.0", unten, oben, 39),
            ("1.0.0", unten, unten, 3),  # diese Zelle hat die neue Version nicht mehr
            ("1.1.0", unten, oben, 25),
            ("1.1.0", oben, unten, 15),
            ("2.0.0", oben, oben, 7),  # nicht freigegeben
        ]
        for version in ("1.0.0", "1.1.0", "2.0.0"):
            stand.gerechnet(1, version)
        for version, von, nach, anzahl in zeilen:
            sitzung.add(
                FaktKollektiv(
                    **stand.schluessel(1, version),
                    klasse_von_key=von.klasse_key,
                    klasse_nach_key=nach.klasse_key,
                    anzahl_schwingspiele=anzahl,
                )
            )
        sitzung.flush()

        sicht = sitzung.execute(
            text(
                "SELECT von, nach, schwingbreite, mittelwert, richtung, einheit, "
                "anzahl_schwingspiele, version "
                "FROM kennwerte.sicht_kollektiv ORDER BY richtung DESC"
            )
        ).all()

    assert [tuple(z) for z in sicht] == [
        (-4000.0, 6000.0, 10_000.0, 1000.0, "steigend", "N", 25, "1.1.0"),
        (6000.0, -4000.0, 10_000.0, 1000.0, "fallend", "N", 15, "1.1.0"),
    ]


def test_migration_des_kollektivs_weigert_sich_bei_vorhandenen_daten(leere_datenbank: str) -> None:
    auf_stand(leere_datenbank, "0003")
    motor = create_engine(leere_datenbank)
    with motor.begin() as verbindung:
        for anweisung in [
            "INSERT INTO kennwerte.rechenvorschrift (version) VALUES ('1.0.0')",
            "INSERT INTO kennwerte.dim_pruefstand (buch_id, name) VALUES (1, 'P1')",
            "INSERT INTO kennwerte.dim_versuch (buch_id, name) VALUES (1, 'P1-V001')",
            "INSERT INTO kennwerte.dim_messdatei (buch_id, schluessel, gueltige_fassung) "
            "VALUES (1, 'rohdaten/P1/x.tdms', 1)",
            "INSERT INTO kennwerte.dim_kanal (signal, messgroesse, einheit) "
            "VALUES ('kraft_ist', 'Kraft', 'N')",
            "INSERT INTO kennwerte.dim_klasse "
            "(messgroesse, grenzen_fassung, nummer, untergrenze, obergrenze, einheit) "
            "VALUES ('Kraft', 1, 1, 0, 1000, 'N')",
            "INSERT INTO kennwerte.fakt_kollektiv (messdatei_key, kanal_key, klasse_key, fassung, "
            "version, pruefstand_key, versuch_key, datum_key, anzahl_schwingspiele) "
            "VALUES (1, 1, 1, 1, '1.0.0', 1, 1, 20260304, 40)",
        ]:
            verbindung.execute(text(anweisung))
    motor.dispose()

    with pytest.raises(RuntimeError, match="enthält Daten"):
        auf_stand(leere_datenbank, "0004")
