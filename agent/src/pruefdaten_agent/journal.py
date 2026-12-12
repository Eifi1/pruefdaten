"""Das Journal des Übergabedienstes: eine SQLite-Datei auf dem Messrechner.

Es merkt sich je übergebener Datei den Schlüssel im Speicher, die Prüfsumme und wann sie
hochgeladen, quittiert und lokal gelöscht wurde. Damit erkennt der Dienst eine doppelte
Lieferung an der Prüfsumme und legt eine Nachlieferung unter demselben Schlüssel ab.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS uebergabe (
    id INTEGER PRIMARY KEY,
    datei TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    groesse INTEGER NOT NULL,
    geaendert_ns INTEGER NOT NULL,
    fassung TEXT NOT NULL,
    hochgeladen_am TEXT NOT NULL,
    bestaetigt_am TEXT,
    geloescht_am TEXT
);
CREATE INDEX IF NOT EXISTS uebergabe_datei ON uebergabe (datei, id);
CREATE TABLE IF NOT EXISTS meldung (
    datei TEXT PRIMARY KEY,
    geaendert_ns INTEGER NOT NULL,
    gemeldet_am TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Eintrag:
    id: int
    datei: str
    schluessel: str
    sha256: str
    groesse: int
    geaendert_ns: int
    fassung: str
    hochgeladen_am: datetime
    bestaetigt_am: datetime | None
    geloescht_am: datetime | None


def _zeit(text: str | None) -> datetime | None:
    return None if text is None else datetime.fromisoformat(text)


class Journal:
    def __init__(self, pfad: Path) -> None:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(pfad, isolation_level=None)
        self.db.executescript(SCHEMA)

    def schliesse(self) -> None:
        self.db.close()

    def _eintraege(self, bedingung: str, werte: tuple[object, ...] = ()) -> list[Eintrag]:
        zeilen = self.db.execute(
            "SELECT id, datei, schluessel, sha256, groesse, geaendert_ns, fassung, "
            f"hochgeladen_am, bestaetigt_am, geloescht_am FROM uebergabe {bedingung}",
            werte,
        ).fetchall()
        return [
            Eintrag(
                id=z[0],
                datei=z[1],
                schluessel=z[2],
                sha256=z[3],
                groesse=z[4],
                geaendert_ns=z[5],
                fassung=z[6],
                hochgeladen_am=datetime.fromisoformat(z[7]),
                bestaetigt_am=_zeit(z[8]),
                geloescht_am=_zeit(z[9]),
            )
            for z in zeilen
        ]

    def letzter(self, datei: str) -> Eintrag | None:
        """Die jüngste Lieferung dieser Datei."""
        gefunden = self._eintraege("WHERE datei = ? ORDER BY id DESC LIMIT 1", (datei,))
        return gefunden[0] if gefunden else None

    def juengste(self) -> list[Eintrag]:
        """Je Datei die jüngste Lieferung, die älteste Quittung zuerst."""
        return self._eintraege(
            "WHERE id IN (SELECT max(id) FROM uebergabe GROUP BY datei) ORDER BY bestaetigt_am, id"
        )

    def unbestaetigt(self) -> list[Eintrag]:
        return self._eintraege("WHERE bestaetigt_am IS NULL ORDER BY id")

    def trage_ein(
        self,
        datei: str,
        schluessel: str,
        sha256: str,
        groesse: int,
        geaendert_ns: int,
        fassung: str,
        jetzt: datetime,
    ) -> None:
        self.db.execute(
            "INSERT INTO uebergabe (datei, schluessel, sha256, groesse, geaendert_ns, fassung, "
            "hochgeladen_am) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (datei, schluessel, sha256, groesse, geaendert_ns, fassung, jetzt.isoformat()),
        )

    def wieder_da(self, eintrag: Eintrag, geaendert_ns: int) -> None:
        """Dieselbe Datei liegt mit gleichem Inhalt erneut im Ordner."""
        self.db.execute(
            "UPDATE uebergabe SET geaendert_ns = ?, geloescht_am = NULL WHERE id = ?",
            (geaendert_ns, eintrag.id),
        )

    def bestaetige(self, eintrag: Eintrag, jetzt: datetime) -> None:
        self.db.execute(
            "UPDATE uebergabe SET bestaetigt_am = ? WHERE id = ?", (jetzt.isoformat(), eintrag.id)
        )

    def geloescht(self, eintrag: Eintrag, jetzt: datetime) -> None:
        self.db.execute(
            "UPDATE uebergabe SET geloescht_am = ? WHERE id = ?", (jetzt.isoformat(), eintrag.id)
        )

    def schon_gemeldet(self, datei: str, geaendert_ns: int) -> bool:
        zeile = self.db.execute("SELECT geaendert_ns FROM meldung WHERE datei = ?", (datei,))
        gefunden = zeile.fetchone()
        return gefunden is not None and gefunden[0] == geaendert_ns

    def gemeldet(self, datei: str, geaendert_ns: int, jetzt: datetime) -> None:
        self.db.execute(
            "INSERT INTO meldung (datei, geaendert_ns, gemeldet_am) VALUES (?, ?, ?) "
            "ON CONFLICT (datei) DO UPDATE SET geaendert_ns = excluded.geaendert_ns, "
            "gemeldet_am = excluded.gemeldet_am",
            (datei, geaendert_ns, jetzt.isoformat()),
        )
