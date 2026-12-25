"""Das Journal des Übergabedienstes: eine SQLite-Datei auf dem Messrechner.

Es merkt sich je übergebener Datei den Schlüssel im Speicher, die Prüfsumme und wann sie
hochgeladen, quittiert und lokal gelöscht wurde. Damit erkennt der Dienst eine doppelte
Lieferung an der Prüfsumme und legt eine Nachlieferung unter demselben Schlüssel ab.

Was die Plattform davon erfahren soll, steht zusätzlich in «zu_berichten», in derselben
Transaktion wie die Änderung. Erst wenn der Bericht im Speicher liegt, verschwindet es von
dort. So geht nichts verloren, wenn die Verbindung gerade fehlt.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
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
CREATE TABLE IF NOT EXISTS zu_berichten (
    id INTEGER PRIMARY KEY,
    art TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    am TEXT NOT NULL,
    grund TEXT
);
"""

# Was der Bericht kennt
ABGEHOLT, GELOESCHT, WIEDER_DA = "abgeholt", "geloescht", "wieder_da"
# Warum eine Datei lokal gelöscht wurde
FRIST, PLATZMANGEL = "frist", "platzmangel"

# Ein Journal aus der Zeit vor den Berichten: Was schon geschah, kommt in den ersten Bericht.
# Warum damals gelöscht wurde, weiss es nicht.
_NACHHOLEN = """
INSERT INTO zu_berichten (art, schluessel, sha256, am, grund)
SELECT art, schluessel, sha256, am, grund FROM (
    SELECT 'abgeholt' AS art, schluessel, sha256, bestaetigt_am AS am, NULL AS grund, id, 0 AS n
    FROM uebergabe WHERE bestaetigt_am IS NOT NULL
    UNION ALL
    SELECT 'geloescht', schluessel, sha256, geloescht_am, NULL, id, 1
    FROM uebergabe WHERE geloescht_am IS NOT NULL
) ORDER BY am, id, n
"""


@dataclass(frozen=True)
class Ereignis:
    """Eine Zeile für den nächsten Bericht."""

    id: int
    art: str
    schluessel: str
    sha256: str
    am: str
    grund: str | None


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
        neu = not self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'zu_berichten'"
        ).fetchone()
        alt = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'uebergabe'"
        ).fetchone()
        with self._transaktion():
            for anweisung in SCHEMA.split(";"):
                if anweisung.strip():
                    self.db.execute(anweisung)
            if neu and alt:
                self.db.execute(_NACHHOLEN)

    @contextmanager
    def _transaktion(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def _merke(self, art: str, eintrag: Eintrag, jetzt: datetime, grund: str | None = None) -> None:
        self.db.execute(
            "INSERT INTO zu_berichten (art, schluessel, sha256, am, grund) VALUES (?, ?, ?, ?, ?)",
            (art, eintrag.schluessel, eintrag.sha256, jetzt.isoformat(), grund),
        )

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

    def wieder_da(self, eintrag: Eintrag, geaendert_ns: int, jetzt: datetime) -> None:
        """Dieselbe Datei liegt mit gleichem Inhalt erneut im Ordner."""
        with self._transaktion():
            self.db.execute(
                "UPDATE uebergabe SET geaendert_ns = ?, geloescht_am = NULL WHERE id = ?",
                (geaendert_ns, eintrag.id),
            )
            if eintrag.geloescht_am is not None:
                self._merke(WIEDER_DA, eintrag, jetzt)

    def bestaetige(self, eintrag: Eintrag, jetzt: datetime) -> None:
        with self._transaktion():
            self.db.execute(
                "UPDATE uebergabe SET bestaetigt_am = ? WHERE id = ?",
                (jetzt.isoformat(), eintrag.id),
            )
            self._merke(ABGEHOLT, eintrag, jetzt)

    def geloescht(self, eintrag: Eintrag, jetzt: datetime, grund: str = FRIST) -> None:
        with self._transaktion():
            self.db.execute(
                "UPDATE uebergabe SET geloescht_am = ? WHERE id = ?",
                (jetzt.isoformat(), eintrag.id),
            )
            self._merke(GELOESCHT, eintrag, jetzt, grund)

    def lokal_vorhanden(self) -> int:
        """Übergebene Dateien, die noch auf dem Messrechner liegen."""
        return sum(1 for e in self.juengste() if e.geloescht_am is None)

    def zu_berichten(self) -> list[Ereignis]:
        return [
            Ereignis(*zeile)
            for zeile in self.db.execute(
                "SELECT id, art, schluessel, sha256, am, grund FROM zu_berichten ORDER BY id"
            )
        ]

    def berichtet(self, bis: int) -> None:
        """Der Bericht mit allem bis zu dieser Nummer liegt im Speicher."""
        self.db.execute("DELETE FROM zu_berichten WHERE id <= ?", (bis,))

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
