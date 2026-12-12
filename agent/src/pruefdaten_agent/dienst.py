"""Ein Durchlauf des Übergabedienstes.

  1. Fertige Dateien mit Prüfsumme hochladen
  2. Quittungen der Plattform abholen
  3. Quittierte Dateien nach der Frist lokal löschen, bei Platzmangel früher
  4. Liegen gebliebene vorläufige Dateien melden
  5. Lebenszeichen hinterlassen

Gelöscht wird nur, was quittiert ist und noch denselben Inhalt hat wie beim Hochladen.
"""

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pruefdaten_agent import (
    LEBENSZEICHEN,
    MELDUNGEN,
    ROHDATEN,
    VORLAEUFIG,
    schluessel_quittung,
)
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import Eintrag, Journal
from pruefdaten_agent.speicher import Speicher


@dataclass
class Bericht:
    hochgeladen: list[str] = field(default_factory=list)
    uebergangen: list[str] = field(default_factory=list)  # gleicher Inhalt war schon übergeben
    bestaetigt: list[str] = field(default_factory=list)
    geloescht: list[str] = field(default_factory=list)
    gemeldet: list[str] = field(default_factory=list)
    fehler: dict[str, str] = field(default_factory=dict)


def sha256(pfad: Path) -> str:
    summe = hashlib.sha256()
    with pfad.open("rb") as datei:
        while stueck := datei.read(1024 * 1024):
            summe.update(stueck)
    return summe.hexdigest()


def _als_json(**werte: object) -> bytes:
    return json.dumps(werte, ensure_ascii=False, indent=1).encode()


class Uebergabe:
    def __init__(
        self,
        einstellung: Einstellung,
        speicher: Speicher,
        journal: Journal,
        freier_platz: Callable[[], int] | None = None,
    ) -> None:
        self.e = einstellung
        self.speicher = speicher
        self.journal = journal
        self.freier_platz = freier_platz or (lambda: shutil.disk_usage(self.e.ordner).free)

    def durchlauf(self, jetzt: datetime | None = None) -> Bericht:
        jetzt = jetzt or datetime.now(UTC)
        bericht = Bericht()
        self._hochladen(jetzt, bericht)
        self._quittungen(jetzt, bericht)
        self._loeschen(jetzt, bericht)
        self._vorlaeufige_melden(jetzt, bericht)
        self._lebenszeichen(jetzt)
        return bericht

    # --- 1. Hochladen --------------------------------------------------------------------

    def _fertige_dateien(self, jetzt: datetime) -> list[Path]:
        dateien = [p for p in sorted(self.e.ordner.rglob(self.e.muster)) if p.is_file()]
        if self.e.wartefrist is None:
            return dateien
        grenze = (jetzt - self.e.wartefrist).timestamp()
        return [p for p in dateien if p.stat().st_mtime <= grenze]

    def _name(self, pfad: Path) -> str:
        return pfad.relative_to(self.e.ordner).as_posix()

    def _neuer_schluessel(self, name: str, geaendert: float) -> str:
        tag = datetime.fromtimestamp(geaendert, UTC)
        return f"{ROHDATEN}/{self.e.pruefstand}/{tag:%Y/%m/%d}/{name}"

    def _hochladen(self, jetzt: datetime, bericht: Bericht) -> None:
        for pfad in self._fertige_dateien(jetzt):
            name = self._name(pfad)
            stand = pfad.stat()
            bekannt = self.journal.letzter(name)
            unveraendert = (
                bekannt is not None
                and bekannt.geloescht_am is None
                and (bekannt.groesse, bekannt.geaendert_ns) == (stand.st_size, stand.st_mtime_ns)
            )
            if unveraendert:
                continue
            summe = sha256(pfad)
            if bekannt is not None and bekannt.sha256 == summe:
                self.journal.wieder_da(bekannt, stand.st_mtime_ns)
                bericht.uebergangen.append(name)
                continue
            # Eine Nachlieferung behält den Schlüssel und wird im Speicher zur neuen Fassung
            schluessel = (
                bekannt.schluessel if bekannt else self._neuer_schluessel(name, stand.st_mtime)
            )
            try:
                fassung = self.speicher.lege_ab(schluessel, pfad, summe)
            except Exception as fehler:
                # Nichts eintragen: Der nächste Durchlauf versucht es wieder
                bericht.fehler[name] = f"{type(fehler).__name__}: {fehler}"
                continue
            self.journal.trage_ein(
                name, schluessel, summe, stand.st_size, stand.st_mtime_ns, fassung, jetzt
            )
            bericht.hochgeladen.append(name)

    # --- 2. Quittungen -------------------------------------------------------------------

    def _quittungen(self, jetzt: datetime, bericht: Bericht) -> None:
        for eintrag in self.journal.unbestaetigt():
            try:
                roh = self.speicher.lies(schluessel_quittung(eintrag.schluessel, eintrag.sha256))
            except Exception as fehler:
                bericht.fehler[eintrag.datei] = f"{type(fehler).__name__}: {fehler}"
                continue
            if roh is None:
                continue
            quittung = json.loads(roh)
            if quittung.get("sha256") == eintrag.sha256:
                self.journal.bestaetige(eintrag, jetzt)
                bericht.bestaetigt.append(eintrag.datei)

    # --- 3. Löschen ----------------------------------------------------------------------

    def _loeschbar(self, eintrag: Eintrag) -> Path | None:
        """Die lokale Datei, wenn sie quittiert ist und noch denselben Inhalt hat."""
        if eintrag.bestaetigt_am is None or eintrag.geloescht_am is not None:
            return None
        pfad = self.e.ordner / eintrag.datei
        if not pfad.is_file() or sha256(pfad) != eintrag.sha256:
            return None
        return pfad

    def _loeschen(self, jetzt: datetime, bericht: Bericht) -> None:
        for eintrag in self.journal.juengste():  # die älteste Quittung zuerst
            pfad = self._loeschbar(eintrag)
            if pfad is None or eintrag.bestaetigt_am is None:
                continue
            frist_um = jetzt - eintrag.bestaetigt_am >= self.e.aufbewahrung
            platzmangel = self.freier_platz() < self.e.mindestens_frei_byte
            if frist_um or platzmangel:
                pfad.unlink()
                self.journal.geloescht(eintrag, jetzt)
                bericht.geloescht.append(eintrag.datei)

    # --- 4. Liegen gebliebene vorläufige Dateien -----------------------------------------

    def _vorlaeufige_melden(self, jetzt: datetime, bericht: Bericht) -> None:
        grenze = (jetzt - self.e.frist_vorlaeufig).timestamp()
        for pfad in sorted(self.e.ordner.rglob(self.e.muster + VORLAEUFIG)):
            stand = pfad.stat()
            name = self._name(pfad)
            if stand.st_mtime > grenze or self.journal.schon_gemeldet(name, stand.st_mtime_ns):
                continue
            meldung = _als_json(
                art="liegen_geblieben",
                pruefstand=self.e.pruefstand,
                datei=name,
                groesse_byte=stand.st_size,
                letzte_aenderung=datetime.fromtimestamp(stand.st_mtime, UTC).isoformat(),
                gemeldet_am=jetzt.isoformat(),
            )
            try:
                self.speicher.schreibe(f"{MELDUNGEN}/{self.e.pruefstand}/{name}.json", meldung)
            except Exception as fehler:
                bericht.fehler[name] = f"{type(fehler).__name__}: {fehler}"
                continue
            self.journal.gemeldet(name, stand.st_mtime_ns, jetzt)
            bericht.gemeldet.append(name)

    # --- 5. Lebenszeichen ----------------------------------------------------------------

    def _lebenszeichen(self, jetzt: datetime) -> None:
        zeichen = _als_json(
            pruefstand=self.e.pruefstand,
            zeit=jetzt.isoformat(),
            wartet_auf_quittung=len(self.journal.unbestaetigt()),
        )
        try:
            self.speicher.schreibe(f"{LEBENSZEICHEN}/{self.e.pruefstand}.json", zeichen)
        except Exception:
            # Ohne Verbindung fehlt das Lebenszeichen. Genau das soll die Statusseite zeigen.
            return
