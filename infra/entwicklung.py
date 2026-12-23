"""Lokale Entwicklung ohne Container: alle Dienste als Prozesse, Änderungen sofort sichtbar.

  make entwicklung       starten, Ctrl+C hält alles an. Läuft schon eine, wird sie
                         angehalten und neu gestartet.
  make entwicklung-aus   eine laufende Entwicklung aus einem anderen Terminal anhalten

Die Datenbank ist der lokale PostgreSQL 17 auf Port 5432, er läuft ohnehin. Vor dem Start
kommt das Schema auf den neuesten Stand, und die Datenbank der Steuerung wird angelegt.
Gestartet werden dann, in dieser Reihenfolge:

  ereignisse     Empfänger der Tests
  schnittstelle  startet bei jeder Änderung am Python-Code neu
  speicher       RustFS aus .werkzeuge/, die Daten in daten/speicher
  steuerung      Dagster, der Arbeitsordner in daten/steuerung
  oberflaeche    Vite, lädt bei jeder Änderung an der Oberfläche neu
  pruefstaende   simulierte Prüfstände mit Übergabediensten, schreiben auf Anstoss aus der
                 Oberfläche; nur in der Entwicklung

Der Speicher meldet neue Objekte an Schnittstelle und Empfänger und findet sie nur, wenn
sie schon laufen. Ist er bereit, wird der Bucket eingerichtet. Neuer Code der Steuerung
wirkt erst nach «Reload definitions» in Dagster. Endet ein Dienst von selbst, hält das
Skript die anderen an.

Die Zugänge kommen aus infra/lokal.env, deshalb startet make entwicklung das Skript mit
uv run --env-file infra/lokal.env.
"""

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import IO

from botocore.exceptions import ClientError
from infra.einrichten import BUCKET, ZIEL_PLATTFORM, richte_ein, verbinde
from infra.werkzeuge import rustfs

from pruefdaten_datenbank.migrieren import auf_stand
from pruefdaten_steuerung.einrichten import lege_an

WURZEL = Path(__file__).resolve().parent.parent
DATEN = WURZEL / "daten"
SPEICHER = DATEN / "speicher"
STEUERUNG = DATEN / "steuerung"
OBERFLAECHE = WURZEL / "oberflaeche"
KENNUNG = DATEN / "entwicklung.pid"
NOETIG = ["PRUEFDATEN_DB", "STEUERUNG_DB", "SPEICHER_ZUGANG", "SPEICHER_GEHEIMNIS"]
FARBEN = ["36", "33", "35", "32", "34"]


@dataclass
class Dienst:
    name: str
    befehl: list[str]
    bereit: str  # Adresse, die antwortet, sobald der Dienst bereit ist
    ports: list[int]
    ordner: Path = WURZEL
    umgebung: dict[str, str] = field(default_factory=dict)


def dienste(programm_speicher: Path) -> list[list[Dienst]]:
    """Die Dienste in Stufen: Jede Stufe startet, wenn die vorige bereit ist."""
    zugang, geheimnis = os.environ["SPEICHER_ZUGANG"], os.environ["SPEICHER_GEHEIMNIS"]
    ereignisse = Dienst(
        "ereignisse",
        [sys.executable, "infra/speicherpruefung/empfaenger.py"],
        "http://127.0.0.1:9010/",
        [9010],
    )
    schnittstelle = Dienst(
        "schnittstelle",
        ["schnittstelle", "--neuladen", "--port", "9020"],
        "http://127.0.0.1:9020/",
        [9020],
        # Nur hier: Die erfundenen Personen aus infra/lokal.env gelten, ohne Anmeldung
        umgebung={"SCHNITTSTELLE_PERSONENWECHSEL": "ja"},
    )
    speicher = Dienst(
        "speicher",
        [str(programm_speicher), "server", str(SPEICHER)],
        "http://127.0.0.1:9000/health",
        [9000, 9001],
        umgebung={
            "RUSTFS_ACCESS_KEY": zugang,
            "RUSTFS_SECRET_KEY": geheimnis,
            "RUSTFS_ADDRESS": "127.0.0.1:9000",
            "RUSTFS_CONSOLE_ADDRESS": "127.0.0.1:9001",
            "RUSTFS_CONSOLE_ENABLE": "true",
            # Dieselben zwei Ziele wie in infra/compose.yaml, nur ohne Container dazwischen
            "RUSTFS_NOTIFY_ENABLE": "true",
            "RUSTFS_NOTIFY_WEBHOOK_ENABLE_PLATTFORM": "on",
            "RUSTFS_NOTIFY_WEBHOOK_ENDPOINT_PLATTFORM": "http://127.0.0.1:9020/ereignis",
            "RUSTFS_NOTIFY_WEBHOOK_QUEUE_DIR_PLATTFORM": str(SPEICHER / ".meldungen-plattform"),
            "RUSTFS_NOTIFY_WEBHOOK_ENABLE_PRIMARY": "on",
            "RUSTFS_NOTIFY_WEBHOOK_ENDPOINT_PRIMARY": "http://127.0.0.1:9010/ereignis",
            "RUSTFS_NOTIFY_WEBHOOK_QUEUE_DIR_PRIMARY": str(SPEICHER / ".meldungen"),
            "RUSTFS_OUTBOUND_ALLOW_ORIGINS": "http://127.0.0.1:9010,http://127.0.0.1:9020",
        },
    )
    steuerung = Dienst(
        "steuerung",
        [
            "dagster",
            "dev",
            "--host",
            "127.0.0.1",
            "--port",
            "3000",
            "--workspace",
            str(WURZEL / "infra/steuerung/workspace.yaml"),
        ],
        "http://127.0.0.1:3000/server_info",
        [3000],
        umgebung={"DAGSTER_HOME": str(STEUERUNG)},
    )
    oberflaeche = Dienst(
        "oberflaeche",
        ["node_modules/.bin/vite", "--host", "127.0.0.1", "--port", "8080", "--strictPort"],
        "http://127.0.0.1:8080/",
        [8080],
        ordner=OBERFLAECHE,
    )
    # Nur hier, nicht in den Containern: Prüfstände, die auf Anstoss aus der Oberfläche
    # Lastzyklen schreiben, mit ihren Übergabediensten
    pruefstaende = Dienst(
        "pruefstaende",
        ["pruefstaende"],
        "http://127.0.0.1:9030/simulation/",
        [9030],
    )
    return [[ereignisse, schnittstelle], [speicher], [steuerung, oberflaeche, pruefstaende]]


class Entwicklung:
    """Startet die Dienste, reicht ihre Ausgabe weiter und hält sie gemeinsam an."""

    def __init__(self) -> None:
        self.laufend: list[tuple[Dienst, subprocess.Popen[bytes]]] = []
        self.ausgabe = threading.Lock()
        self.anhalten = threading.Event()

    def melde(self, name: str, zeile: str) -> None:
        nummer = sum(ord(z) for z in name) % len(FARBEN)
        vorne = f"{name:>13} │ "
        if sys.stdout.isatty():
            vorne = f"\033[{FARBEN[nummer]}m{vorne}\033[0m"
        with self.ausgabe:
            print(f"{vorne}{zeile}", flush=True)

    def _weiterreichen(self, name: str, strom: IO[bytes]) -> None:
        for roh in strom:
            self.melde(name, roh.decode(errors="replace").rstrip())

    def starte(self, dienst: Dienst) -> None:
        prozess = subprocess.Popen(
            dienst.befehl,
            cwd=dienst.ordner,
            env={**os.environ, **dienst.umgebung},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            # Eine eigene Gruppe je Dienst: Beim Anhalten enden auch seine Unterprozesse
            start_new_session=True,
        )
        assert prozess.stdout is not None
        threading.Thread(
            target=self._weiterreichen, args=(dienst.name, prozess.stdout), daemon=True
        ).start()
        self.laufend.append((dienst, prozess))

    def warte_auf(self, dienst: Dienst, frist: float = 120) -> None:
        prozess = next(p for d, p in self.laufend if d is dienst)
        ende = time.monotonic() + frist
        while time.monotonic() < ende and not self.anhalten.is_set():
            if prozess.poll() is not None:
                raise SystemExit(f"{dienst.name} ist beim Start beendet worden")
            try:
                urllib.request.urlopen(dienst.bereit, timeout=2).close()
                return
            except urllib.error.HTTPError as antwort:
                if antwort.code < 500:
                    return  # Er antwortet, wenn auch nicht mit 200
                time.sleep(0.3)  # 503: RustFS antwortet schon, ist aber noch nicht bereit
            except OSError:
                time.sleep(0.3)
        if not self.anhalten.is_set():
            raise SystemExit(f"{dienst.name} ist nach {frist:.0f} s nicht bereit")

    def halte_an(self) -> None:
        for dienst, prozess in reversed(self.laufend):
            if prozess.poll() is None:
                self.melde(dienst.name, "wird angehalten")
                os.killpg(prozess.pid, signal.SIGTERM)
        ende = time.monotonic() + 15
        for dienst, prozess in reversed(self.laufend):
            try:
                prozess.wait(timeout=max(0.1, ende - time.monotonic()))
            except subprocess.TimeoutExpired:
                self.melde(dienst.name, "reagiert nicht, wird beendet")
                os.killpg(prozess.pid, signal.SIGKILL)
                prozess.wait()

    def beendet(self) -> Dienst | None:
        return next((d for d, p in self.laufend if p.poll() is not None), None)


def belegte_ports(stufen: list[list[Dienst]]) -> list[int]:
    belegt = []
    for port in sorted(p for stufe in stufen for d in stufe for p in d.ports):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                belegt.append(port)
    return belegt


def vorbereiten() -> Path:
    """Alles, was vor dem ersten Dienst stehen muss. Gibt den Pfad zu RustFS zurück."""
    fehlend = [n for n in NOETIG if not os.environ.get(n)]
    if fehlend:
        raise SystemExit(f"{', '.join(fehlend)} fehlt. Start mit: make entwicklung")
    try:
        auf_stand()
    except Exception as fehler:
        raise SystemExit(
            f"Die Datenbank ist nicht erreichbar ({type(fehler).__name__}). "
            "Läuft der lokale PostgreSQL 17 auf Port 5432? Prüfen mit: pg_lsclusters"
        ) from fehler
    print("Schema der Datenbank ist auf dem neuesten Stand", flush=True)
    lege_an(os.environ["STEUERUNG_DB"])
    STEUERUNG.mkdir(parents=True, exist_ok=True)
    shutil.copy(WURZEL / "infra/steuerung/dagster.yaml", STEUERUNG / "dagster.yaml")
    SPEICHER.mkdir(parents=True, exist_ok=True)
    if not (OBERFLAECHE / "node_modules").exists():
        subprocess.run(["npm", "ci"], cwd=OBERFLAECHE, check=True)
    return rustfs()


def uebersicht() -> str:
    return (
        "\n  Alles läuft. Änderungen an Oberfläche und Schnittstelle wirken sofort.\n\n"
        "  Oberfläche     http://localhost:8080        angemeldet, Person oben wechseln\n"
        "  Steuerung      http://localhost:3000\n"
        "  Schnittstelle  http://localhost:9020/docs\n"
        "  Prüfstände     http://localhost:8080/pruefstaende   simuliert, nur hier\n"
        "  Speicher       http://localhost:9001/rustfs/console/\n\n"
        "  Ctrl+C hält alles an.\n"
    )


def richte_speicher_ein(
    anhalten: threading.Event,
    frist: float = 60,
    einrichten: Callable[[], None] = lambda: richte_ein(verbinde(), BUCKET, ZIEL_PLATTFORM),
) -> None:
    """Richtet den Bucket ein, sobald RustFS Anfragen annimmt.

    /health meldet bereit, bevor der Speicher selbst so weit ist, vor allem nach einem
    Neustart. Bis dahin antwortet er mit 503: dann in einer Sekunde noch einmal.
    """
    ende = time.monotonic() + frist
    gemeldet = False
    while True:
        try:
            einrichten()
            return
        except ClientError as fehler:
            antwort = fehler.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if antwort != 503 or time.monotonic() > ende or anhalten.is_set():
                raise
        if not gemeldet:
            print("Der Speicher nimmt noch keine Anfragen an, warte", flush=True)
            gemeldet = True
        time.sleep(1)


def laeuft_schon() -> int | None:
    """Der Prozess einer Entwicklung, die schon läuft, sonst None.

    Nur wenn der Prozess aus der Kennung wirklich diese Entwicklung ist: Nach einem Absturz
    kann die Nummer längst einem anderen Programm gehören.
    """
    try:
        kennung = int(KENNUNG.read_text())
        aufruf = Path(f"/proc/{kennung}/cmdline").read_bytes()
    except OSError, ValueError:
        return None
    return kennung if b"infra.entwicklung" in aufruf and kennung != os.getpid() else None


def starte_alles() -> int:
    if (kennung := laeuft_schon()) is not None:
        print(f"Es läuft schon eine Entwicklung (Prozess {kennung}), sie startet neu", flush=True)
        halte_laufende_an()
    programm_speicher = vorbereiten()
    stufen = dienste(programm_speicher)
    # Ein eben angehaltener Dienst gibt seinen Port nicht immer sofort frei
    frist = time.monotonic() + 10
    while (belegt := belegte_ports(stufen)) and time.monotonic() < frist:
        time.sleep(0.5)
    if belegt:
        raise SystemExit(
            f"Port {', '.join(map(str, belegt))} ist belegt. Läuft die Umgebung in "
            "Containern (make umgebung-aus) oder eine zweite Entwicklung (make entwicklung-aus)?"
        )
    entwicklung = Entwicklung()

    def auf_signal(_nummer: int, _rahmen: FrameType | None) -> None:
        entwicklung.anhalten.set()

    for nummer in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(nummer, auf_signal)
    KENNUNG.write_text(str(os.getpid()))
    try:
        for stufe in stufen:
            for dienst in stufe:
                entwicklung.starte(dienst)
            for dienst in stufe:
                entwicklung.warte_auf(dienst)
            if stufe[0].name == "speicher" and not entwicklung.anhalten.is_set():
                richte_speicher_ein(entwicklung.anhalten)
                print(f"Bucket {BUCKET} ist eingerichtet und meldet an die Plattform", flush=True)
        if not entwicklung.anhalten.is_set():
            print(uebersicht(), flush=True)
        while not entwicklung.anhalten.wait(0.5):
            if (vorbei := entwicklung.beendet()) is not None:
                entwicklung.melde(vorbei.name, "hat sich beendet, die anderen werden angehalten")
                return 1
        return 0
    finally:
        entwicklung.halte_an()
        KENNUNG.unlink(missing_ok=True)


def halte_laufende_an() -> None:
    if not KENNUNG.exists():
        print("Es läuft keine Entwicklung")
        return
    kennung = int(KENNUNG.read_text())
    try:
        os.kill(kennung, signal.SIGTERM)
    except ProcessLookupError:
        KENNUNG.unlink(missing_ok=True)
        print("Es läuft keine Entwicklung mehr")
        return
    for _ in range(100):
        if not KENNUNG.exists():
            print("Entwicklung angehalten")
            return
        time.sleep(0.2)
    raise SystemExit(f"Die Entwicklung (Prozess {kennung}) hält nicht an")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lokale Entwicklung ohne Container.")
    ap.add_argument("--aus", action="store_true", help="eine laufende Entwicklung anhalten")
    if ap.parse_args().aus:
        halte_laufende_an()
    else:
        sys.exit(starte_alles())
