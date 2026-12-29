"""FE-Rechnungen mit Datenbank und echtem CalculiX, bis in die Schnittstelle."""

import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import dagster as dg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from umgebungstests.conftest import ENDPUNKT, GEHEIMNIS, ZUGANG

from pruefdaten_datenbank.modelle import FeFeld, FeInkrement, FeIteration, FeRechnung, FeZustand
from pruefdaten_datenbank.verbindung import Sitzungen, adresse_von
from pruefdaten_plattform.fe.auftrag import (
    VERSTUMMT_NACH,
    SchonBeendet,
    beende_verstummte,
    brich_ab,
    lege_an,
    wartende,
)
from pruefdaten_plattform.fe.modell import Eingaben
from pruefdaten_plattform.fe.rechnen import rechne
from pruefdaten_plattform.fe.solver import Lokal, Slurm
from pruefdaten_plattform.zugriff import Zugriff
from pruefdaten_schnittstelle import lokal
from pruefdaten_schnittstelle.anwendung import anwendung
from pruefdaten_schnittstelle.zugang import Person
from pruefdaten_steuerung.definitionen import Plattform, angelegte_fe_rechnungen, fe_rechnen

ZUGLAST = Eingaben(0.6, -0.3, "grob", 1e-5)
# Stark gestaucht mit einem Rest, der sich nicht weiter teilen lässt: Das konvergiert nicht
ZU_VIEL = Eingaben(-40, None, "grob", 0.5)
LANG = Eingaben(0.6, -0.3, "fein", 1e-5)

LEA = {"Authorization": "Bearer lea-0000000000000000"}
PAUL = {"Authorization": "Bearer paul-000000000000000"}
PERSONEN = {
    "lea-0000000000000000": Person("Lea Lesen", frozenset({"lesen"}), "k-lea"),
    "paul-000000000000000": Person("Paul Prüfer", frozenset({"lesen", "pruefen"}), "k-paul"),
}


def hole(sitzungen: Sitzungen, nummer: int) -> FeRechnung:
    with sitzungen() as s:
        return s.get_one(FeRechnung, nummer)


def zaehle(sitzungen: Sitzungen, nummer: int) -> int:
    with sitzungen() as s:
        return s.scalar(select(func.count()).where(FeIteration.rechnung_id == nummer)) or 0


def warte_bis(bedingung: Callable[[], bool], frist: float = 30) -> None:
    ende = time.monotonic() + frist
    while not bedingung():
        assert time.monotonic() < ende, "nicht rechtzeitig eingetreten"
        time.sleep(0.05)


def test_eine_rechnung_verbucht_jede_iteration_und_jedes_inkrement(sitzungen: Sitzungen) -> None:
    nummer = lege_an(sitzungen, "Zug", ZUGLAST, "test")

    assert rechne(sitzungen, nummer) == "fertig"

    r = hole(sitzungen, nummer)
    assert (r.status, r.fehler) == ("fertig", None)
    assert r.solver is not None
    assert r.solver.startswith("CalculiX 2.")
    with sitzungen() as s:
        inkremente = s.scalars(select(FeInkrement).order_by(FeInkrement.nummer)).all()
        iterationen = s.scalars(select(FeIteration).order_by(FeIteration.nummer)).all()
    assert inkremente[-1].modellzeit == pytest.approx(2.0)
    assert {i.schritt for i in inkremente} == {1, 2}
    # Beide Dateien des Solvers erzählen dasselbe, und nichts ging unterwegs verloren
    assert len(iterationen) == sum(i.iterationen for i in inkremente)
    assert [i.nummer for i in iterationen] == list(range(1, len(iterationen) + 1))
    # Jede Iteration weiss, wo sie klemmte, jedes konvergierte Inkrement, was es ergab
    assert all(i.restkraft_knoten and i.restkraft_richtung in (1, 2, 3) for i in iterationen)
    with sitzungen() as s:
        zustaende = s.scalars(select(FeZustand).order_by(FeZustand.nummer)).all()
        felder = s.scalars(select(FeFeld).order_by(FeFeld.schritt)).all()
    assert [z.nummer for z in zustaende] == [i.nummer for i in inkremente if i.konvergiert]
    assert zustaende[-1].weg_mm == pytest.approx(-0.3)
    assert max(z.kraft_n for z in zustaende) > 0 > zustaende[-1].kraft_n  # erst Zug, dann Druck
    assert [(f.schritt, f.modellzeit) for f in felder] == [(1, 1.0), (2, 2.0)]
    assert rechne(sitzungen, nummer) is None  # ein zweiter Lauf rechnet nicht noch einmal


def test_was_nicht_konvergiert_ist_gescheitert_mit_grund(sitzungen: Sitzungen) -> None:
    nummer = lege_an(sitzungen, "Zu viel", ZU_VIEL, "test")

    assert rechne(sitzungen, nummer) == "gescheitert"

    assert "increment size smaller than minimum" in (hole(sitzungen, nummer).fehler or "")
    with sitzungen() as s:
        assert s.scalars(select(FeInkrement.konvergiert)).all().count(False) >= 1


def test_ohne_solver_kommt_eine_klare_meldung(sitzungen: Sitzungen) -> None:
    nummer = lege_an(sitzungen, "Ohne", ZUGLAST, "test")

    assert rechne(sitzungen, nummer, Lokal("gibt-es-nicht")) == "gescheitert"
    assert hole(sitzungen, nummer).fehler == "CalculiX ist hier nicht installiert"


def test_zu_lange_wird_angehalten(sitzungen: Sitzungen) -> None:
    nummer = lege_an(sitzungen, "Lang", LANG, "test")

    assert rechne(sitzungen, nummer, frist_s=0.5) == "gescheitert"
    assert "angehalten" in (hole(sitzungen, nummer).fehler or "")


def test_fortschritt_kommt_waehrend_der_rechnung_und_abbrechen_haelt_sie_an(
    sitzungen: Sitzungen,
) -> None:
    nummer = lege_an(sitzungen, "Lang", LANG, "test")
    lauf = threading.Thread(target=rechne, args=(sitzungen, nummer))
    lauf.start()
    try:
        warte_bis(lambda: zaehle(sitzungen, nummer) >= 2)
        assert hole(sitzungen, nummer).status == "rechnet"
    finally:
        brich_ab(sitzungen, nummer, "test")
        lauf.join(timeout=30)

    assert not lauf.is_alive()
    assert hole(sitzungen, nummer).status == "abgebrochen"
    with pytest.raises(SchonBeendet):
        brich_ab(sitzungen, nummer, "test")


def test_was_wartet_endet_beim_abbrechen_sofort(sitzungen: Sitzungen) -> None:
    nummer = lege_an(sitzungen, "Wartet", ZUGLAST, "test")

    brich_ab(sitzungen, nummer, "test")

    assert hole(sitzungen, nummer).status == "abgebrochen"
    assert rechne(sitzungen, nummer) is None


def test_ein_verstummter_lauf_gilt_als_gescheitert(sitzungen: Sitzungen) -> None:
    verstummt, laufend = (lege_an(sitzungen, n, ZUGLAST, "test") for n in ("a", "b"))
    with sitzungen.begin() as s:
        s.execute(update(FeRechnung).values(status="rechnet", gemeldet_am=func.now()))
        s.execute(
            update(FeRechnung)
            .where(FeRechnung.id == verstummt)
            .values(gemeldet_am=func.now() - VERSTUMMT_NACH - timedelta(seconds=1))
        )

    assert beende_verstummte(sitzungen) == [verstummt]
    assert hole(sitzungen, verstummt).status == "gescheitert"
    assert hole(sitzungen, laufend).status == "rechnet"


# Jeder Test zählt seine Rechnungen von 1 an. Die Aufträge im Cluster heissen darum gleich, und
# zwei Tests gleichzeitig brächen einander ab.
nacheinander = pytest.mark.xdist_group("cluster")


@pytest.fixture
def cluster() -> Iterator[Slurm]:
    """Ein echter Cluster, wenn hier einer erreichbar ist: SLURM_CONF und ein gemeinsamer Ordner."""
    ordner = os.environ.get("FE_TEST_SLURM_ORDNER")
    if not ordner:
        pytest.skip("FE_TEST_SLURM_ORDNER nennt keinen Ordner eines Clusters")
    eigener = Path(tempfile.mkdtemp(prefix="test-", dir=ordner))
    yield Slurm(eigener)
    eigener.rmdir()  # scheitert, wenn eine Rechnung etwas liegen liess


@nacheinander
def test_auf_dem_cluster_kommt_dasselbe_heraus(sitzungen: Sitzungen, cluster: Slurm) -> None:
    hier, dort = (lege_an(sitzungen, n, ZUGLAST, "test") for n in ("hier", "dort"))

    assert rechne(sitzungen, hier, Lokal()) == "fertig"
    assert rechne(sitzungen, dort, cluster) == "fertig"

    assert re.fullmatch(r"Slurm, Auftrag \d+, auf \S+", hole(sitzungen, dort).rechnet_auf or "")
    with sitzungen() as s:
        kraefte = [
            s.scalars(
                select(FeZustand.kraft_n)
                .where(FeZustand.rechnung_id == n)
                .order_by(FeZustand.nummer)
            ).all()
            for n in (hier, dort)
        ]
    assert kraefte[0] == pytest.approx(kraefte[1], rel=1e-3)
    assert zaehle(sitzungen, hier) == zaehle(sitzungen, dort)


@nacheinander
def test_abbrechen_nimmt_den_auftrag_vom_cluster(sitzungen: Sitzungen, cluster: Slurm) -> None:
    nummer = lege_an(sitzungen, "Lang", LANG, "test")
    lauf = threading.Thread(target=rechne, args=(sitzungen, nummer, cluster))
    lauf.start()
    try:
        warte_bis(lambda: zaehle(sitzungen, nummer) >= 2)
    finally:
        brich_ab(sitzungen, nummer, "test")
        lauf.join(timeout=60)

    assert hole(sitzungen, nummer).status == "abgebrochen"
    name = f"pruefdaten-fe-{nummer}"
    noch_da = subprocess.run(
        ["squeue", "-h", "-n", name], capture_output=True, text=True, check=True
    )
    assert noch_da.stdout == ""


@nacheinander
def test_was_der_cluster_ablehnt_steht_an_der_rechnung(
    sitzungen: Sitzungen, cluster: Slurm
) -> None:
    ablehnend = Slurm(cluster.wurzel, optionen=("--partition=gibt-es-nicht",))
    ohne_solver = Slurm(cluster.wurzel, solver="gibt-es-nicht")
    a, b = (lege_an(sitzungen, n, ZUGLAST, "test") for n in ("a", "b"))

    assert rechne(sitzungen, a, ablehnend) == "gescheitert"
    assert "nahm den Auftrag nicht an" in (hole(sitzungen, a).fehler or "")
    assert rechne(sitzungen, b, ohne_solver) == "gescheitert"
    assert hole(sitzungen, b).fehler == "CalculiX ist hier nicht installiert"


@nacheinander
def test_beendet_der_cluster_den_auftrag_selbst_steht_das_da(
    sitzungen: Sitzungen, cluster: Slurm
) -> None:
    nummer = lege_an(sitzungen, "Lang", LANG, "test")
    lauf = threading.Thread(target=rechne, args=(sitzungen, nummer, cluster))
    lauf.start()
    warte_bis(lambda: zaehle(sitzungen, nummer) >= 2)
    subprocess.run(["scancel", "-n", f"pruefdaten-fe-{nummer}"], check=True)
    lauf.join(timeout=60)

    r = hole(sitzungen, nummer)
    assert r.status == "gescheitert"
    assert "bevor der Solver fertig war" in (r.fehler or "")


def test_ohne_slurm_oder_ordner_kommt_eine_klare_meldung(
    sitzungen: Sitzungen, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ohne_ordner, ohne_slurm = (lege_an(sitzungen, n, ZUGLAST, "test") for n in ("a", "b"))

    assert rechne(sitzungen, ohne_ordner, Slurm(tmp_path / "fehlt")) == "gescheitert"
    assert "gibt es hier nicht" in (hole(sitzungen, ohne_ordner).fehler or "")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert rechne(sitzungen, ohne_slurm, Slurm(tmp_path)) == "gescheitert"
    assert hole(sitzungen, ohne_slurm).fehler == "Slurm ist hier nicht installiert: sbatch"


def test_die_steuerung_startet_je_rechnung_einen_lauf(sitzungen: Sitzungen, bucket: str) -> None:
    plattform = Plattform(
        datenbank=adresse_von(sitzungen),
        endpunkt=ENDPUNKT,
        bucket=bucket,
        zugang=ZUGANG,
        geheimnis=GEHEIMNIS,
    )
    nummer = lege_an(sitzungen, "Zug", ZUGLAST, "test")
    with dg.DagsterInstance.ephemeral() as instanz:
        kontext = dg.build_sensor_context(instanz, resources={"plattform": plattform})
        anforderungen = angelegte_fe_rechnungen(kontext)
    assert isinstance(anforderungen, list)
    (a,) = anforderungen

    ergebnis = fe_rechnen.execute_in_process(
        run_config=a.run_config, resources={"plattform": plattform}
    )

    assert ergebnis.success
    assert a.tags["fe_rechnung"] == str(nummer)
    assert hole(sitzungen, nummer).status == "fertig"
    assert wartende(sitzungen) == []


def test_schnittstelle_startet_zeigt_und_bricht_ab(zugriff: Zugriff) -> None:
    api = TestClient(anwendung(zugriff, "pruefdaten", lokal.verfahren(PERSONEN)))
    angaben = {"name": " Zug ", "weg_mm": 0.6, "rueckweg_mm": -0.3, "netz": "grob"}

    assert api.post("/api/fe-rechnungen", json=angaben, headers=LEA).status_code == 403
    leer = {**angaben, "name": " "}
    assert api.post("/api/fe-rechnungen", json=leer, headers=PAUL).status_code == 422
    nummer = api.post("/api/fe-rechnungen", json=angaben, headers=PAUL).json()["rechnung"]["id"]
    rechne(zugriff.sitzungen, nummer)

    verlauf = api.get(f"/api/fe-rechnungen/{nummer}", headers=LEA).json()
    r = verlauf["rechnung"]
    assert (r["name"], r["status"], r["angelegt_von"]) == ("Zug", "fertig", "Paul Prüfer")
    assert r["modellzeit"] == pytest.approx(r["modellzeit_gesamt"])
    assert r["iterationen"] == len(verlauf["iterationen"]) > 0
    assert [f["schritt"] for f in verlauf["felder"]] == [1, 2]
    assert len(verlauf["felder"][0]["punkte"]) == 3 * 13
    assert verlauf["groesste_restkraft"]["nummer"] == verlauf["iterationen"][-1]["restkraft_knoten"]
    assert verlauf["inkremente"][-1]["zustand"]["weg_mm"] == pytest.approx(-0.3)
    assert api.get("/api/fe-rechnungen", headers=LEA).json() == [r]
    zu_spaet = api.post(f"/api/fe-rechnungen/{nummer}/abbruch", headers=PAUL)
    assert zu_spaet.status_code == 409
    assert api.get("/api/fe-rechnungen/999", headers=LEA).status_code == 404
    assert "FE-Rechnung Zug gestartet" in [
        h["was"] for h in api.get("/api/ich/handlungen", headers=PAUL).json()
    ]
