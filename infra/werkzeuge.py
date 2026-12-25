"""Programme der lokalen Entwicklung, die weder uv noch npm liefern. Mehrfach ausführbar.

  uv run python infra/werkzeuge.py

Bisher eines: der Objektspeicher RustFS, in derselben Version wie das Abbild in
infra/compose.yaml. Er landet in .werkzeuge/, das nicht ins Repository gehört. Die
Prüfsummen stehen hier, damit ein verändertes Archiv auffällt, bevor es ausgepackt wird.
"""

import hashlib
import platform
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

RUSTFS_VERSION = "1.0.7"
# Archiv je Betriebssystem und Prozessor, mit der SHA-256 aus SHA256SUMS der Veröffentlichung
RUSTFS_ARCHIVE = {
    ("Linux", "x86_64"): (
        "rustfs-linux-x86_64-musl-v1.0.7.zip",
        "c90a40ba8cdc1468c71029a4d65fdd13449720183d3a8e00bc61ab09fcd448a5",
    ),
    ("Linux", "aarch64"): (
        "rustfs-linux-aarch64-musl-v1.0.7.zip",
        "e2c6d45105dd05df2f35547fbebfacf40dfba6ec4f8c31b86e30934faea79e76",
    ),
    ("Darwin", "arm64"): (
        "rustfs-macos-aarch64-v1.0.7.zip",
        "4b8c7cf06c9b1c640bf48efdb92f0ab6857cac2836f591f3642c81d2d2f0813f",
    ),
}
QUELLE = "https://github.com/rustfs/rustfs/releases/download"
ORDNER = Path(__file__).resolve().parent.parent / ".werkzeuge"


def rustfs(ordner: Path = ORDNER) -> Path:
    """Pfad zum Programm. Fehlt es, wird es heruntergeladen, geprüft und ausgepackt."""
    ziel = ordner / f"rustfs-{RUSTFS_VERSION}" / "rustfs"
    if ziel.exists():
        return ziel
    rechner = (platform.system(), platform.machine())
    if rechner not in RUSTFS_ARCHIVE:
        raise SystemExit(f"Für {rechner[0]} auf {rechner[1]} ist kein RustFS hinterlegt")
    name, erwartet = RUSTFS_ARCHIVE[rechner]
    print(f"Lade RustFS {RUSTFS_VERSION} ({name}) nach {ziel.parent}", flush=True)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ordner) as zwischen:
        archiv = Path(zwischen) / name
        pruefsumme = hashlib.sha256()
        adresse = f"{QUELLE}/{RUSTFS_VERSION}/{name}"
        with urllib.request.urlopen(adresse) as antwort, archiv.open("wb") as datei:
            while block := antwort.read(1 << 20):
                pruefsumme.update(block)
                datei.write(block)
        if pruefsumme.hexdigest() != erwartet:
            raise SystemExit(f"Die Prüfsumme von {name} stimmt nicht, nichts ausgepackt")
        with zipfile.ZipFile(archiv) as paket:
            programm = next(
                (e for e in paket.infolist() if Path(e.filename).name == "rustfs"), None
            )
            if programm is None:
                raise SystemExit(f"In {name} fehlt das Programm rustfs")
            with paket.open(programm) as quelle, (Path(zwischen) / "rustfs").open("wb") as aus:
                shutil.copyfileobj(quelle, aus)
        (Path(zwischen) / "rustfs").chmod(0o755)
        (Path(zwischen) / "rustfs").rename(ziel)
    return ziel


if __name__ == "__main__":
    print(rustfs())
