"""Was mehrere Tests der Umgebung brauchen."""

import base64
import hashlib
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import select

from pruefdaten_agent.dienst import Uebergabe
from pruefdaten_datenbank.modelle import Datei, Ereignis, Fassung
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform.speicher import S3Speicher

type Hochladen = Callable[[Path, str], str]
type Messrechner = Callable[[str], Uebergabe]

# Das Prüfprogramm der PDF Association, festgelegt auf eine Fassung
VERAPDF = "verapdf/cli@sha256:63368707c56282f201d51c04b6697e0f25ba80fae48a855955cecb31512f2d88"


def lade_hoch(speicher: S3Speicher, pfad: Path, schluessel: str) -> str:
    """Legt eine Datei mit Prüfsumme ab, wie der Übergabedienst es tut. Gibt die SHA-256 zurück."""
    inhalt = pfad.read_bytes()
    summe = hashlib.sha256(inhalt)
    speicher.s3.put_object(
        Bucket=speicher.bucket,
        Key=schluessel,
        Body=inhalt,
        ChecksumSHA256=base64.b64encode(summe.digest()).decode(),
    )
    return summe.hexdigest()


def fassungen(sitzungen: Sitzungen, schluessel: str) -> list[Fassung]:
    with sitzungen() as sitzung:
        return list(
            sitzung.scalars(
                select(Fassung)
                .join(Datei, Datei.id == Fassung.datei_id)
                .where(Datei.schluessel == schluessel)
                .order_by(Fassung.nummer)
            )
        )


def ereignisse(sitzungen: Sitzungen) -> list[tuple[str | None, str, str | None]]:
    """Alle Ereignisse der Buchführung als (Status alt, Status neu, Grund)."""
    with sitzungen() as sitzung:
        return [
            (e.status_alt, e.status_neu, e.grund)
            for e in sitzung.scalars(select(Ereignis).order_by(Ereignis.id))
        ]


def datei(sitzungen: Sitzungen, schluessel: str) -> Datei:
    with sitzungen() as sitzung:
        return sitzung.scalars(select(Datei).where(Datei.schluessel == schluessel)).one()


def pruefe_pdfa(ordner: Path) -> None:
    """Alle PDF im Ordner mit veraPDF gegen PDF/A-3b. Ohne Docker geht das nur in der Pipeline."""
    if (
        shutil.which("docker") is None
        or subprocess.run(["docker", "info"], capture_output=True, check=False).returncode
    ):
        pytest.skip("Für veraPDF braucht es Docker")
    ordner.chmod(0o755)
    lauf = subprocess.run(
        [
            *("docker", "run", "--rm", "--network", "none", "-v", f"{ordner}:/data:ro"),
            *(VERAPDF, "--flavour", "3b", "--format", "text", "-v"),
            *(f"/data/{pdf.name}" for pdf in sorted(ordner.glob("*.pdf"))),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert lauf.stdout.splitlines() == [
        f"PASS /data/{pdf.name} 3b" for pdf in sorted(ordner.glob("*.pdf"))
    ], lauf.stdout + lauf.stderr
