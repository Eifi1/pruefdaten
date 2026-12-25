"""Die lokale Entwicklung ohne Container muss zur Umgebung in Containern passen."""

import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from infra import entwicklung as modul
from infra.entwicklung import Dienst, Entwicklung, dienste, laeuft_schon, richte_speicher_ein
from infra.werkzeuge import RUSTFS_ARCHIVE, RUSTFS_VERSION

COMPOSE = (Path(__file__).resolve().parent.parent / "infra/compose.yaml").read_text()


@pytest.fixture
def alle(monkeypatch: pytest.MonkeyPatch) -> list[Dienst]:
    """Die Dienste in der Reihenfolge, in der sie starten."""
    monkeypatch.setenv("SPEICHER_ZUGANG", "pruefdaten")
    monkeypatch.setenv("SPEICHER_GEHEIMNIS", "nur-lokal-nur-lokal")
    return [dienst for stufe in dienste(Path("rustfs")) for dienst in stufe]


def test_der_speicher_hat_dieselbe_version_wie_in_den_containern() -> None:
    abbild = re.search(r"image: rustfs/rustfs:(\S+)", COMPOSE)

    assert abbild is not None
    assert abbild[1] == RUSTFS_VERSION
    assert all(RUSTFS_VERSION in archiv for archiv, _ in RUSTFS_ARCHIVE.values())


def test_der_speicher_hat_dieselben_einstellungen_wie_in_den_containern(
    alle: list[Dienst],
) -> None:
    speicher = next(d for d in alle if d.name == "speicher")

    assert set(speicher.umgebung) == set(re.findall(r"^\s+(RUSTFS_\w+):", COMPOSE, re.M))


def test_der_speicher_startet_nach_den_zielen_seiner_meldungen(alle: list[Dienst]) -> None:
    namen = [d.name for d in alle]

    assert namen.index("speicher") > namen.index("schnittstelle")
    assert namen.index("speicher") > namen.index("ereignisse")


def test_die_dienste_belegen_dieselben_ports_wie_in_den_containern(alle: list[Dienst]) -> None:
    ports = [p for d in alle for p in d.ports]
    in_containern = {int(p) for p in re.findall(r'- "127\.0\.0\.1:(\d+):\d+"', COMPOSE)}

    assert len(ports) == len(set(ports))
    # Die Datenbank weicht ab: lokal der PostgreSQL auf 5432, im Container 5433. Und der
    # Anmeldedienst auf 8081 fehlt lokal, dort gibt es die erfundenen Personen
    assert in_containern - set(ports) == {5433, 8081}


def test_ein_dienst_mit_503_ist_noch_nicht_bereit() -> None:
    """RustFS antwortet beim Start eine Weile mit 503, dann erst lässt er den Bucket einrichten."""
    antworten = [503, 503, 404]
    gefragt: list[int] = []

    class Antwort(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            code = antworten[min(len(gefragt), len(antworten) - 1)]
            gefragt.append(code)
            self.send_response(code)
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Antwort) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        dienst = Dienst("probe", ["sleep"], f"http://127.0.0.1:{server.server_port}/", [])
        entwicklung = Entwicklung()
        with subprocess.Popen(["sleep", "30"]) as prozess:
            entwicklung.laufend.append((dienst, prozess))
            entwicklung.warte_auf(dienst, frist=10)
            prozess.kill()
        server.shutdown()

    assert gefragt == [503, 503, 404]  # 404 heisst: er antwortet, also bereit


def test_erkennt_nur_eine_laufende_entwicklung(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Die Kennung allein reicht nicht: Die Nummer kann einem anderen Programm gehören."""
    kennung = tmp_path / "entwicklung.pid"
    monkeypatch.setattr(modul, "KENNUNG", kennung)
    assert laeuft_schon() is None

    andere = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    entwicklung = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "infra.entwicklung"]
    )
    try:
        kennung.write_text(str(andere.pid))
        assert laeuft_schon() is None
        kennung.write_text(str(entwicklung.pid))
        assert laeuft_schon() == entwicklung.pid
    finally:
        for prozess in (andere, entwicklung):
            prozess.kill()
            prozess.wait()


def abgelehnt(status: int) -> ClientError:
    """Eine Antwort des Speichers mit diesem Status, wie botocore sie wirft."""
    return ClientError(
        {
            "Error": {"Code": str(status)},
            "ResponseMetadata": {
                "HTTPStatusCode": status,
                "HTTPHeaders": {},
                "HostId": "",
                "RequestId": "",
                "RetryAttempts": 0,
            },
        },
        "CreateBucket",
    )


def test_der_bucket_wird_eingerichtet_sobald_der_speicher_annimmt() -> None:
    """Nach einem Neustart meldet RustFS bereit und lehnt trotzdem noch mit 503 ab."""
    versuche = []

    def einrichten() -> None:
        versuche.append(1)
        if len(versuche) < 3:
            raise abgelehnt(503)

    richte_speicher_ein(threading.Event(), frist=10, einrichten=einrichten)

    assert len(versuche) == 3


def test_ein_anderer_fehler_des_speichers_bricht_sofort_ab() -> None:
    def einrichten() -> None:
        raise abgelehnt(403)

    with pytest.raises(ClientError):
        richte_speicher_ein(threading.Event(), frist=10, einrichten=einrichten)


def test_die_container_sind_nur_von_diesem_rechner_aus_erreichbar() -> None:
    # Ihre Kennwörter stehen im Repository
    ports = re.findall(r'^\s+- "([\d.:]+:\d+)"', COMPOSE, re.M)

    assert ports
    assert [p for p in ports if not p.startswith("127.0.0.1:")] == []
