"""Die Steuerung gegen Speicher und Datenbank: Sensor, Wiederholung, Abgleich, Neuberechnung."""

from pathlib import Path
from typing import Any

import dagster as dg
import pytest
from sqlalchemy import select
from umgebungstests.conftest import ENDPUNKT, GEHEIMNIS, ZUGANG
from umgebungstests.hilfen import Hochladen, datei, ereignisse

from pruefdaten_datenbank.modelle import Abgleichslauf, FaktKennwertDatei
from pruefdaten_datenbank.verbindung import Sitzungen, adresse_von
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import stosse_an, verarbeite
from pruefdaten_plattform.verbuchen import verbuche
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_lastzyklus
from pruefdaten_steuerung.definitionen import (
    JE_DURCHGANG,
    SCHLUESSEL_DES_LAUFS,
    WIEDERHOLUNGEN,
    Plattform,
    abgleichen,
    eingegangene_dateien,
    nachzurechnende_dateien,
    neuberechnung,
    neue,
    verarbeiten_auftrag,
)

P1 = dauerlaeufe(gesamt=20)[0]
OHNE_PAUSE = verarbeiten_auftrag(pause_s=0)


def schluessel(nr: int) -> str:
    return f"rohdaten/P1/2026/03/04/P1-V001_{nr:04d}.tdms"


@pytest.fixture
def plattform(sitzungen: Sitzungen, bucket: str) -> Plattform:
    """Der Zugang der Steuerung zur Datenbank und zum Bucket dieses Tests."""
    adresse = adresse_von(sitzungen)
    return Plattform(
        datenbank=adresse, endpunkt=ENDPUNKT, bucket=bucket, zugang=ZUGANG, geheimnis=GEHEIMNIS
    )


@pytest.fixture
def instanz() -> dg.DagsterInstance:
    return dg.DagsterInstance.ephemeral()


@pytest.fixture
def liefere(zugriff: Zugriff, lade_hoch: Hochladen, tmp_path: Path) -> Any:
    def liefern(nr: int) -> int:
        lade_hoch(schreibe_lastzyklus(P1, nr, tmp_path, zufall(1, P1, nr)), schluessel(nr))
        nummer = verbuche(zugriff, schluessel(nr)).datei_id
        assert nummer is not None
        return nummer

    return liefern


def anforderungen(plattform: Plattform) -> list[dg.RunRequest]:
    with dg.DagsterInstance.ephemeral() as leer:
        kontext = dg.build_sensor_context(leer, resources={"plattform": plattform})
        ergebnis = eingegangene_dateien(kontext)
    return ergebnis if isinstance(ergebnis, list) else []


def test_sensor_startet_je_eingegangener_datei_einen_lauf(
    plattform: Plattform, sitzungen: Sitzungen, liefere: Any
) -> None:
    liefere(1)
    liefere(2)

    offen = anforderungen(plattform)

    assert [a.tags["schluessel"] for a in offen] == [schluessel(1), schluessel(2)]
    for a in offen:
        ergebnis = OHNE_PAUSE.execute_in_process(
            run_config=a.run_config, resources={"plattform": plattform}
        )
        assert ergebnis.success
        assert ergebnis.output_for_node("verarbeite_datei") == "geprueft"
    assert datei(sitzungen, schluessel(1)).status == "geprueft"
    assert anforderungen(plattform) == []  # nichts wartet mehr


def test_quarantaene_ist_ein_ergebnis_und_wird_nicht_wiederholt(
    plattform: Plattform, zugriff: Zugriff, s3: Any, bucket: str
) -> None:
    ziel = "rohdaten/P1/2026/03/04/notiz.tdms"
    s3.put_object(Bucket=bucket, Key=ziel, Body=b"keine Messdatei")
    verbuche(zugriff, ziel)
    (a,) = anforderungen(plattform)

    ergebnis = OHNE_PAUSE.execute_in_process(
        run_config=a.run_config, resources={"plattform": plattform}
    )

    assert ergebnis.success
    assert ergebnis.output_for_node("verarbeite_datei") == "quarantaene"
    versuche = [e for e in ergebnis.all_events if e.event_type_value == "STEP_UP_FOR_RETRY"]
    assert versuche == []
    assert anforderungen(plattform) == []


def test_technischer_fehler_wird_wiederholt_und_dann_vermerkt(
    plattform: Plattform, sitzungen: Sitzungen, speicher: S3Speicher, liefere: Any
) -> None:
    nummer = liefere(1)
    (a,) = anforderungen(plattform)
    ohne_speicher = Plattform(
        datenbank=plattform.datenbank,
        endpunkt="http://localhost:1",  # dort antwortet niemand
        bucket=plattform.bucket,
        zugang=ZUGANG,
        geheimnis=GEHEIMNIS,
    )

    ergebnis = OHNE_PAUSE.execute_in_process(
        run_config=a.run_config, resources={"plattform": ohne_speicher}, raise_on_error=False
    )

    assert not ergebnis.success
    wiederholt = [e for e in ergebnis.all_events if e.event_type_value == "STEP_UP_FOR_RETRY"]
    assert len(wiederholt) == WIEDERHOLUNGEN
    gebucht = datei(sitzungen, schluessel(1))
    assert gebucht.status == "eingegangen"  # nicht in Quarantäne: An der Datei liegt es nicht
    assert gebucht.fehlversuche == WIEDERHOLUNGEN + 1
    assert gebucht.fehler is not None
    assert "localhost:1" in gebucht.fehler
    # Der Sensor versucht es nicht endlos weiter. Jemand muss den Lauf neu anstossen.
    assert anforderungen(plattform) == []

    stosse_an(sitzungen, nummer, wer="Verwaltung")

    (neu,) = anforderungen(plattform)
    assert neu.run_key != a.run_key
    assert OHNE_PAUSE.execute_in_process(
        run_config=neu.run_config, resources={"plattform": plattform}
    ).success
    gebucht = datei(sitzungen, schluessel(1))
    assert (gebucht.status, gebucht.fehler, gebucht.fehlversuche) == ("geprueft", None, 0)
    assert [e[2] for e in ereignisse(sitzungen)] == [
        "Fassung 1 eingegangen",
        "Erneut angestossen",
        f"Kennwerte mit Version {VERSION}",
    ]


def test_abgleich_wird_in_der_buchfuehrung_festgehalten(
    plattform: Plattform, sitzungen: Sitzungen, lade_hoch: Hochladen, tmp_path: Path
) -> None:
    lade_hoch(schreibe_lastzyklus(P1, 1, tmp_path, zufall(1, P1, 1)), schluessel(1))  # nie gemeldet

    assert abgleichen.execute_in_process(resources={"plattform": plattform}).success
    assert abgleichen.execute_in_process(resources={"plattform": plattform}).success

    with sitzungen() as sitzung:
        laeufe = list(sitzung.scalars(select(Abgleichslauf).order_by(Abgleichslauf.id)))
    assert [(lauf.wer, lauf.nachverbucht) for lauf in laeufe] == [
        ("steuerung", 1),
        ("steuerung", 0),
    ]
    assert laeufe[0].schluessel["nachverbucht"] == [schluessel(1)]
    assert [a.tags["schluessel"] for a in anforderungen(plattform)] == [schluessel(1)]


def test_nach_der_freigabe_werden_aeltere_dateien_von_selbst_nachgerechnet(
    plattform: Plattform, zugriff: Zugriff, instanz: dg.DagsterInstance, liefere: Any
) -> None:
    for nr in (1, 2):
        verarbeite(zugriff, liefere(nr), version="0.9.0")  # die alte Version
    kontext = dg.build_sensor_context(instanz, resources={"plattform": plattform})

    vorher = nachzurechnende_dateien(kontext)
    assert isinstance(vorher, dg.SkipReason)  # die installierte Version ist nicht freigegeben

    gib_frei(zugriff.sitzungen, VERSION, "Fachverantwortung")
    laeufe = nachzurechnende_dateien(kontext)

    assert isinstance(laeufe, list)
    assert [a.tags["nachrechnen"] for a in laeufe] == [VERSION, VERSION]
    for a in laeufe:
        assert OHNE_PAUSE.execute_in_process(
            run_config=a.run_config, resources={"plattform": plattform}
        ).success
    with zugriff.sitzungen() as sitzung:
        je_version = sorted(sitzung.scalars(select(FaktKennwertDatei.version)))
    assert je_version == ["0.9.0", "0.9.0", VERSION, VERSION]
    assert isinstance(nachzurechnende_dateien(kontext), dg.SkipReason)  # nichts mehr zu tun
    assert [e[2] for e in ereignisse(zugriff.sitzungen)].count(
        f"Kennwerte mit Version {VERSION}"
    ) == 0


def test_neuberechnung_rechnet_nach_was_der_neuen_version_fehlt(
    plattform: Plattform, zugriff: Zugriff, liefere: Any
) -> None:
    for nr in (1, 2):
        verarbeite(zugriff, liefere(nr), version="0.9.0")  # die alte Version

    ergebnis = neuberechnung.execute_in_process(resources={"plattform": plattform})

    assert ergebnis.success
    with zugriff.sitzungen() as sitzung:
        je_version = sorted(sitzung.scalars(select(FaktKennwertDatei.version)))
    assert je_version == ["0.9.0", "0.9.0", VERSION, VERSION]


def test_schon_angeforderte_versperren_den_uebrigen_nicht_den_weg(
    instanz: dg.DagsterInstance,
) -> None:
    """Dagster übergeht jeden Schlüssel, zu dem es schon einen Lauf gibt."""
    alle = [dg.RunRequest(run_key=f"{n}") for n in range(JE_DURCHGANG + 30)]
    assert neue(instanz, alle) == alle[:JE_DURCHGANG]

    for a in alle[:JE_DURCHGANG]:
        instanz.create_run_for_job(abgleichen, tags={SCHLUESSEL_DES_LAUFS: a.run_key or ""})

    assert neue(instanz, alle) == alle[JE_DURCHGANG:]
