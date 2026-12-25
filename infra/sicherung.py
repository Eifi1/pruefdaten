"""Sicherung der Datenbank und Probe der Wiederherstellung, für Entwicklung und Umgebung.

  uv run python -m infra.sicherung sichern   Sicherung nach daten/sicherung schreiben
  uv run python -m infra.sicherung proben    jüngste Sicherung in eine leere Datenbank
                                             einspielen und prüfen, dann wieder entfernen

Eine Sicherung, die nie eingespielt wurde, ist eine Hoffnung. Die Probe spielt sie ein und
vergleicht die Zahl der Zeilen je Tabelle mit dem, was beim Sichern gezählt wurde. Gezählt
und gesichert wird im selben Schnappschuss, auch wenn währenddessen Dateien eingehen.

Gesichert wird, was sich nicht neu rechnen lässt: die Buchführung mit Ereignissen,
Freigaben und Korrekturen. Die Kennwerte sind mitgesichert, liessen sich aber aus den
Rohdaten neu aufbauen. Die Rohdaten selbst schützt der Speicher: Fassungen, Löschschutz
und ein Spiegel an einem zweiten Ort.
"""

import argparse
import json
import os
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

from infra.testdatenbank import entferne_datenbank
from sqlalchemy import URL, Connection, create_engine, make_url, text

from pruefdaten_datenbank.modelle import BUCH, KENNWERTE
from pruefdaten_datenbank.verbindung import adresse

ZIEL = Path("daten/sicherung")


def werkzeug(name: str, quelle: URL) -> tuple[list[str], dict[str, str]]:
    """Aufruf von pg_dump oder pg_restore, passend zur Version des Servers.

    In der Entwicklung kommen sie vom lokalen PostgreSQL. Läuft die Datenbank im Container
    (DATENBANK_CONTAINER, so in der Pipeline), laufen sie dort: Auf dem Rechner der Pipeline
    gibt es sie nicht in derselben Version.
    """
    container = os.environ.get("DATENBANK_CONTAINER")
    if container:
        befehl = ["docker", "compose", "-f", "infra/compose.yaml", "exec", "-T", container]
        return [*befehl, name, f"--username={quelle.username}"], dict(os.environ)
    return [
        name,
        f"--host={quelle.host}",
        f"--port={quelle.port or 5432}",
        f"--username={quelle.username}",
        "--no-password",
    ], {**os.environ, "PGPASSWORD": quelle.password or ""}


def zeilen_je_tabelle(verbindung: Connection) -> dict[str, int]:
    tabellen = verbindung.execute(
        text(
            "SELECT table_schema || '.' || table_name FROM information_schema.tables "
            "WHERE table_schema IN (:buch, :kennwerte) AND table_type = 'BASE TABLE' ORDER BY 1"
        ),
        {"buch": BUCH, "kennwerte": KENNWERTE},
    ).scalars()
    return {
        name: verbindung.execute(text(f"SELECT count(*) FROM {name}")).scalar_one()
        for name in tabellen
    }


def sichere(ziel: Path = ZIEL) -> Path:
    """Schreibt die Sicherung und daneben, was sie enthalten muss."""
    ziel.mkdir(parents=True, exist_ok=True)
    quelle = make_url(adresse())
    datei = ziel / f"{quelle.database}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dump"
    motor = create_engine(adresse(), isolation_level="REPEATABLE READ")
    try:
        with motor.connect() as verbindung:
            schnappschuss = verbindung.execute(text("SELECT pg_export_snapshot()")).scalar_one()
            zahlen = zeilen_je_tabelle(verbindung)
            stand = verbindung.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            # Die Sicherung sieht genau den Stand, der eben gezählt wurde
            befehl, umgebung = werkzeug("pg_dump", quelle)
            with datei.open("wb") as ausgabe:
                subprocess.run(
                    [
                        *befehl,
                        "--format=custom",
                        f"--snapshot={schnappschuss}",
                        str(quelle.database),
                    ],
                    stdout=ausgabe,
                    env=umgebung,
                    check=True,
                )
    finally:
        motor.dispose()
    inhalt = {"schema": stand, "zeilen": zahlen, "gesichert_am": datetime.now(UTC).isoformat()}
    datei.with_suffix(".json").write_text(json.dumps(inhalt, indent=1))
    return datei


def probe(datei: Path) -> dict[str, int]:
    """Spielt die Sicherung in eine neue Datenbank ein und vergleicht. Gibt die Zeilen zurück."""
    erwartet = json.loads(datei.with_suffix(".json").read_text())
    quelle = make_url(adresse())
    name = f"probe_{uuid.uuid4().hex[:12]}"
    verwaltung = create_engine(adresse(), isolation_level="AUTOCOMMIT")
    with verwaltung.connect() as verbindung:
        verbindung.execute(text(f"CREATE DATABASE {name}"))
    try:
        befehl, umgebung = werkzeug("pg_restore", quelle)
        with datei.open("rb") as eingabe:
            subprocess.run(
                [*befehl, f"--dbname={name}", "--exit-on-error"],
                stdin=eingabe,
                env=umgebung,
                check=True,
            )
        wiederhergestellt = create_engine(quelle.set(database=name))
        try:
            with wiederhergestellt.connect() as verbindung:
                zahlen = zeilen_je_tabelle(verbindung)
                stand = verbindung.execute(text("SELECT version_num FROM alembic_version"))
                if stand.scalar_one() != erwartet["schema"]:
                    raise RuntimeError("Der Stand des Schemas weicht von der Sicherung ab")
                # Die Sichten gehören zum Schema und müssen nach dem Einspielen antworten
                verbindung.execute(text("SELECT count(*) FROM kennwerte.sicht_kennwerte"))
        finally:
            wiederhergestellt.dispose()
        if zahlen != erwartet["zeilen"]:
            abweichend = {t: (erwartet["zeilen"].get(t), n) for t, n in zahlen.items()}
            raise RuntimeError(f"Die Zahl der Zeilen weicht ab (erwartet, gefunden): {abweichend}")
        return zahlen
    finally:
        with verwaltung.connect() as verbindung:
            entferne_datenbank(verbindung, name)
        verwaltung.dispose()


def juengste(ziel: Path = ZIEL) -> Path:
    sicherungen = sorted(ziel.glob("*.dump"))
    if not sicherungen:
        raise SystemExit(f"In {ziel} liegt keine Sicherung. Zuerst: make sicherung")
    return sicherungen[-1]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sicherung der Datenbank und Probe.")
    ap.add_argument("befehl", choices=["sichern", "proben"])
    a = ap.parse_args()
    if a.befehl == "sichern":
        geschrieben = sichere()
        print(f"{geschrieben}  ({geschrieben.stat().st_size / 1e6:.2f} MB)")
    else:
        gewaehlt = juengste()
        gezaehlt = probe(gewaehlt)
        print(
            f"{gewaehlt.name} eingespielt und geprüft: {sum(gezaehlt.values())} Zeilen in "
            f"{len(gezaehlt)} Tabellen stimmen überein"
        )
