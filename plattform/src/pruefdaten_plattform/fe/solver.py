"""Wo CalculiX rechnet: auf diesem Rechner oder auf einem Cluster mit Slurm.

  FE_SOLVER            Befehl, der den Solver startet (ccx). Auf einem Cluster auch ein eigenes
                       Skript, das vorher ein Modul lädt.
  FE_SLURM_ORDNER      Ordner, den dieser Rechner und die Knoten sehen. Ist er gesetzt, rechnet
                       der Cluster, sonst dieser Rechner.
  FE_SLURM_OPTIONEN    weitere Angaben für sbatch, etwa «--partition=lang --account=labor»

Beide Wege rechnen im selben Ordner mit denselben Dateien. Wer mitliest, merkt keinen Unterschied.
"""

import os
import shlex
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

NAME = "modell"
AUSGABE = "ausgabe.txt"
KERNE = 2
FEHLT = 127  # so endet eine Shell, die den Befehl nicht findet
_KNOTEN = "knoten"  # darin hinterlässt der Auftrag, wo er begonnen hat
_ENDE = "ende"  # und darin, womit der Solver endete
# Die Dateien liest die Plattform viermal je Sekunde, die Warteschlange schont sie
SLURM_FRAGEN_S = 5.0
# So lange darf Slurm nicht antworten oder das Ende eines Auftrags unterwegs sein
SLURM_GEDULD_S = 300.0
ENDE_GEDULD_S = 15.0


class SlurmFehler(Exception):
    """Slurm nahm den Auftrag nicht an oder antwortet nicht."""


class Lauf(Protocol):
    wo: str  # für die Oberfläche
    rechnet: bool  # False, solange er in einer Warteschlange steht

    def beendet(self) -> bool: ...
    def ergebnis(self) -> int | None:
        """Womit der Solver endete. None, wenn er dazu nicht kam."""

    def halte_an(self) -> None: ...


class Rechner(Protocol):
    @property
    def wurzel(self) -> Path | None:
        """Wo die Ordner der Rechnungen liegen. None: wo das System will."""

    def starte(self, ordner: Path, rechnung_id: int, frist_s: float) -> Lauf: ...


class _LokalerLauf:
    wo = "dieser Rechner"
    rechnet = True

    def __init__(self, ordner: Path, solver: str) -> None:
        with (ordner / AUSGABE).open("wb") as ausgabe:
            self._prozess = subprocess.Popen(
                [solver, "-i", NAME],
                cwd=ordner,
                env={**os.environ, "OMP_NUM_THREADS": str(KERNE)},
                stdin=subprocess.DEVNULL,
                stdout=ausgabe,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    def beendet(self) -> bool:
        return self._prozess.poll() is not None

    def ergebnis(self) -> int | None:
        return self._prozess.returncode

    def halte_an(self) -> None:
        if not self.beendet():
            os.killpg(self._prozess.pid, signal.SIGKILL)
        self._prozess.wait()


@dataclass(frozen=True)
class Lokal:
    solver: str = "ccx"
    wurzel: Path | None = None

    def starte(self, ordner: Path, rechnung_id: int, frist_s: float) -> Lauf:
        return _LokalerLauf(ordner, self.solver)


def _slurm(*befehl: str, eingabe: str = "") -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            befehl, input=eingabe, capture_output=True, text=True, timeout=60, check=False
        )
    except subprocess.TimeoutExpired as fehler:
        raise SlurmFehler(f"{befehl[0]} antwortet nicht") from fehler


class _SlurmLauf:
    def __init__(self, ordner: Path, auftrag: str) -> None:
        self._ordner = ordner
        self._auftrag = auftrag
        self.wo = f"Slurm, Auftrag {auftrag}"
        self.rechnet = False
        self._gefragt = self._geantwortet = time.monotonic() - SLURM_FRAGEN_S
        self._weg_seit: float | None = None

    def _frage(self) -> bool:
        """Ob der Auftrag noch in der Warteschlange steht oder rechnet."""
        self._gefragt = time.monotonic()
        try:
            antwort = _slurm("squeue", "-h", "-j", self._auftrag, "-o", "%T|%r")
        except SlurmFehler:
            antwort = None
        if antwort is None or (antwort.returncode and "Invalid job id" not in antwort.stderr):
            # Startet die Verwaltung neu, rechnet der Auftrag trotzdem weiter
            if self._gefragt - self._geantwortet > SLURM_GEDULD_S:
                raise SlurmFehler("Slurm antwortet nicht mehr")
            return True
        self._geantwortet = self._gefragt
        zeile = antwort.stdout.strip()
        if antwort.returncode or not zeile:
            return False
        stand, grund = zeile.split("|", 1)
        if stand == "PENDING" and not self.rechnet:
            # «None» heisst: Slurm hat den Auftrag noch nicht angesehen
            warum = "" if grund == "None" else f" ({grund})"
            self.wo = f"Slurm, Auftrag {self._auftrag}, wartet{warum}"
        return True

    def _sieh_nach_dem_beginn(self) -> None:
        """Den Knoten nennt der Auftrag selbst. So stimmt er auch, wenn er sofort fertig ist."""
        try:
            knoten = (self._ordner / _KNOTEN).read_text().strip()
        except FileNotFoundError:
            return
        self.rechnet = True
        self.wo = f"Slurm, Auftrag {self._auftrag}, auf {knoten}"

    def beendet(self) -> bool:
        if not self.rechnet:
            self._sieh_nach_dem_beginn()
        if (self._ordner / _ENDE).exists():
            return True
        jetzt = time.monotonic()
        if self._weg_seit is not None:
            # Über ein Netzlaufwerk kommt die Datei mit dem Ende manchmal etwas später an
            return jetzt - self._weg_seit > ENDE_GEDULD_S
        if jetzt - self._gefragt >= SLURM_FRAGEN_S and not self._frage():
            self._weg_seit = jetzt
        return False

    def ergebnis(self) -> int | None:
        try:
            return int((self._ordner / _ENDE).read_text())
        except FileNotFoundError:
            return None

    def halte_an(self) -> None:
        if (self._ordner / _ENDE).exists() or self._weg_seit is not None:
            return
        _slurm("scancel", self._auftrag)
        # Danach wird der Ordner gelöscht, vorher soll dort niemand mehr schreiben
        ende = time.monotonic() + ENDE_GEDULD_S
        while self._frage() and time.monotonic() < ende:
            time.sleep(0.5)


@dataclass(frozen=True)
class Slurm:
    wurzel: Path
    solver: str = "ccx"
    optionen: tuple[str, ...] = ()

    def starte(self, ordner: Path, rechnung_id: int, frist_s: float) -> Lauf:
        skript = f"""#!/bin/sh
hostname > {_KNOTEN}.neu && mv {_KNOTEN}.neu {_KNOTEN}
export OMP_NUM_THREADS={KERNE}
{shlex.quote(self.solver)} -i {NAME}
echo $? > {_ENDE}.neu && mv {_ENDE}.neu {_ENDE}
"""
        antwort = _slurm(
            "sbatch",
            "--parsable",
            f"--job-name=pruefdaten-fe-{rechnung_id}",
            f"--chdir={ordner}",
            f"--output={ordner / AUSGABE}",
            "--ntasks=1",
            f"--cpus-per-task={KERNE}",
            f"--time={max(1, round(frist_s / 60))}",
            "--no-requeue",
            # Nur der Pfad: Sonst gingen die Zugänge zu Datenbank und Speicher mit auf den Cluster
            "--export=PATH",
            *self.optionen,
            eingabe=skript,
        )
        if antwort.returncode != 0:
            raise SlurmFehler(f"Slurm nahm den Auftrag nicht an: {antwort.stderr.strip()}")
        return _SlurmLauf(ordner, antwort.stdout.strip().split(";")[0])


def aus_der_umgebung() -> Rechner:
    solver = os.environ.get("FE_SOLVER") or "ccx"
    ordner = os.environ.get("FE_SLURM_ORDNER")
    if not ordner:
        return Lokal(solver)
    optionen = shlex.split(os.environ.get("FE_SLURM_OPTIONEN", ""))
    return Slurm(Path(ordner), solver, tuple(optionen))
