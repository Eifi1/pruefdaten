"""Ein Durchlauf des Übergabedienstes.

  1. Fertige Dateien mit Prüfsumme hochladen
  2. Quittungen der Plattform abholen
  3. Quittierte Dateien nach der Frist lokal löschen, bei Platzmangel früher
  4. Liegen gebliebene vorläufige Dateien melden
  5. Entscheide des Labors zu gemeldeten Dateien ausführen
  6. Berichten, was abgeholt und gelöscht ist
  7. Lebenszeichen hinterlassen

Gelöscht wird nur, was quittiert ist und noch denselben Inhalt hat wie beim Hochladen.
"""

import hashlib
import json
import os
import shutil
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pruefdaten_agent import (
    ABGEBROCHEN,
    FERTIG_SEIT,
    LEBENSZEICHEN,
    ROHDATEN,
    UEBERGEBEN,
    VERWERFEN,
    VORLAEUFIG,
    schluessel_bericht,
    schluessel_entscheid,
    schluessel_meldung,
    schluessel_quittung,
    schluessel_vorgabe,
)
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import FRIST, PLATZMANGEL, Eintrag, Journal
from pruefdaten_agent.mitlesen import Mitlesen
from pruefdaten_agent.speicher import Speicher


@dataclass
class Bericht:
    hochgeladen: list[str] = field(default_factory=list)
    uebergangen: list[str] = field(default_factory=list)  # gleicher Inhalt war schon übergeben
    bestaetigt: list[str] = field(default_factory=list)
    geloescht: list[str] = field(default_factory=list)
    gemeldet: list[str] = field(default_factory=list)
    entschieden: dict[str, str] = field(default_factory=dict)  # Datei -> ausgeführter Entscheid
    berichtet: int = 0  # so viele Ereignisse gingen an die Buchführung
    fehler: dict[str, str] = field(default_factory=dict)
    # Fertige Dateien, die nicht hochgingen, mit Grund. Das Lebenszeichen nennt sie.
    wartend: list[dict[str, object]] = field(default_factory=list)


def sha256(pfad: Path) -> str:
    summe = hashlib.sha256()
    with pfad.open("rb") as datei:
        while stueck := datei.read(1024 * 1024):
            summe.update(stueck)
    return summe.hexdigest()


def _als_json(**werte: object) -> bytes:
    return json.dumps(werte, ensure_ascii=False, indent=1).encode()


def _fertig_seit(geaendert: float) -> str:
    return datetime.fromtimestamp(geaendert, UTC).isoformat()


# So viele wartende Dateien nennt das Lebenszeichen mit Namen, die ältesten zuerst
WARTEND_HOECHSTENS = 20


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
        self.mitlesen = Mitlesen()

    def durchlauf(self, jetzt: datetime | None = None) -> Bericht:
        jetzt = jetzt or datetime.now(UTC)
        bericht = Bericht()
        self._hochladen(jetzt, bericht)
        self._quittungen(jetzt, bericht)
        self._loeschen(jetzt, bericht)
        self._vorlaeufige_melden(jetzt, bericht)
        self._entscheide(jetzt, bericht)
        self._berichten(jetzt, bericht)
        self._lebenszeichen(jetzt, bericht)
        return bericht

    # --- 1. Hochladen --------------------------------------------------------------------

    def _fertige_dateien(self, jetzt: datetime) -> list[Path]:
        dateien = [p for p in sorted(self.e.ordner.rglob(self.e.muster)) if p.is_file()]
        if self.e.wartefrist is None:
            return dateien
        grenze = (jetzt - self.e.wartefrist).timestamp()
        return [p for p in dateien if p.stat().st_mtime <= grenze]

    def _vorlaeufige(self) -> list[tuple[Path, os.stat_result]]:
        """Dateien mit vorläufigem Namen und ihr Stand.

        Das Messprogramm kann eine zwischen dem Auflisten und dem Ansehen fertig umbenennen.
        Dann fehlt sie hier, und der nächste Durchlauf findet sie unter ihrem Namen.
        """
        dateien = []
        for pfad in sorted(self.e.ordner.rglob(self.e.muster + VORLAEUFIG)):
            with suppress(FileNotFoundError):
                dateien.append((pfad, pfad.stat()))
        return dateien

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
                self.journal.wieder_da(bekannt, stand.st_mtime_ns, jetzt)
                bericht.uebergangen.append(name)
                continue
            # Eine Nachlieferung behält den Schlüssel und wird im Speicher zur neuen Fassung
            schluessel = (
                bekannt.schluessel if bekannt else self._neuer_schluessel(name, stand.st_mtime)
            )
            try:
                fassung = self.speicher.lege_ab(
                    schluessel, pfad, summe, {FERTIG_SEIT: _fertig_seit(stand.st_mtime)}
                )
            except Exception as fehler:
                # Nichts eintragen: Der nächste Durchlauf versucht es wieder
                bericht.fehler[name] = f"{type(fehler).__name__}: {fehler}"
                bericht.wartend.append(
                    {
                        "datei": name,
                        "fertig_seit": _fertig_seit(stand.st_mtime),
                        "groesse_byte": stand.st_size,
                        "fehler": bericht.fehler[name],
                    }
                )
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
                self.journal.geloescht(eintrag, jetzt, FRIST if frist_um else PLATZMANGEL)
                bericht.geloescht.append(eintrag.datei)

    # --- 4. Liegen gebliebene vorläufige Dateien -----------------------------------------

    def _vorlaeufige_melden(self, jetzt: datetime, bericht: Bericht) -> None:
        grenze = (jetzt - self.e.frist_vorlaeufig).timestamp()
        for pfad, stand in self._vorlaeufige():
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
                self.speicher.schreibe(schluessel_meldung(self.e.pruefstand, name), meldung)
            except Exception as fehler:
                bericht.fehler[name] = f"{type(fehler).__name__}: {fehler}"
                continue
            self.journal.gemeldet(name, stand.st_mtime_ns, jetzt)
            bericht.gemeldet.append(name)

    # --- 5. Entscheide des Labors --------------------------------------------------------

    def _entscheide(self, jetzt: datetime, bericht: Bericht) -> None:
        """Führt aus, was das Labor zu einer gemeldeten Datei entschieden hat.

        Übergeben: Die Datei geht unter ihrem endgültigen Namen in den Speicher, mit dem
        Merkmal «abgebrochen». Gelöscht wird sie danach wie jede andere, also erst nach
        Quittung und Frist. Verwerfen: Die Datei wird lokal gelöscht.
        """
        for pfad, stand in self._vorlaeufige():
            name = self._name(pfad)
            if not self.journal.schon_gemeldet(name, stand.st_mtime_ns):
                continue  # nicht gemeldet oder seither geändert: Der Lauf lebt vielleicht noch
            if self.journal.letzter(name) is not None:
                continue  # schon übergeben, wartet auf Quittung und Frist
            try:
                roh = self.speicher.lies(schluessel_entscheid(self.e.pruefstand, name))
                if roh is None:
                    continue
                entscheid = json.loads(roh)
                art = entscheid.get("entscheid")
                if art == UEBERGEBEN:
                    summe = sha256(pfad)
                    schluessel = self._neuer_schluessel(
                        name.removesuffix(VORLAEUFIG), stand.st_mtime
                    )
                    fassung = self.speicher.lege_ab(
                        schluessel,
                        pfad,
                        summe,
                        {ABGEBROCHEN: "ja", FERTIG_SEIT: _fertig_seit(stand.st_mtime)},
                    )
                    self.journal.trage_ein(
                        name, schluessel, summe, stand.st_size, stand.st_mtime_ns, fassung, jetzt
                    )
                elif art == VERWERFEN:
                    pfad.unlink()
                else:
                    continue
                # Die Meldung bleibt stehen und trägt jetzt, was aus ihr geworden ist
                bisher = self.speicher.lies(schluessel_meldung(self.e.pruefstand, name))
                erledigt = _als_json(
                    **(json.loads(bisher) if bisher else {}),
                    erledigt=True,
                    entscheid=art,
                    entschieden_von=entscheid.get("wer"),
                    ausgefuehrt_am=jetzt.isoformat(),
                )
                self.speicher.schreibe(schluessel_meldung(self.e.pruefstand, name), erledigt)
            except Exception as fehler:
                bericht.fehler[name] = f"{type(fehler).__name__}: {fehler}"
                continue
            bericht.entschieden[name] = art

    # --- 6. Bericht für die Buchführung --------------------------------------------------

    def _berichten(self, jetzt: datetime, bericht: Bericht) -> None:
        """Was seit dem letzten Bericht abgeholt, gelöscht oder wieder da ist, in einem Objekt.

        Scheitert das Schreiben, bleibt alles im Journal und kommt in den nächsten Bericht.
        """
        offen = self.journal.zu_berichten()
        if not offen:
            return
        inhalt = _als_json(
            pruefstand=self.e.pruefstand,
            zeit=jetzt.isoformat(),
            ereignisse=[
                {
                    "art": e.art,
                    "schluessel": e.schluessel,
                    "sha256": e.sha256,
                    "am": e.am,
                    **({"grund": e.grund} if e.grund else {}),
                }
                for e in offen
            ],
        )
        try:
            self.speicher.schreibe(schluessel_bericht(self.e.pruefstand, jetzt), inhalt)
        except Exception as fehler:
            bericht.fehler["bericht"] = f"{type(fehler).__name__}: {fehler}"
            return
        self.journal.berichtet(offen[-1].id)
        bericht.berichtet = len(offen)

    # --- 7. Lebenszeichen ----------------------------------------------------------------

    def _laufend(self, jetzt: datetime) -> list[dict[str, object]]:
        """Vorläufige Dateien, die das Messprogramm gerade schreibt: der laufende Lastzyklus.

        Liegen gebliebene zählen nicht, die meldet der Dienst eigens.
        """
        grenze = (jetzt - self.e.frist_vorlaeufig).timestamp()
        dateien = [(p, s) for p, s in self._vorlaeufige() if s.st_mtime > grenze]
        dateien = dateien[:WARTEND_HOECHSTENS]
        vorgabe = self._vorgabe() if dateien else None
        self.mitlesen.vergiss_ausser({pfad for pfad, _ in dateien})
        laufend = []
        for pfad, stand in dateien:
            eintrag: dict[str, object] = {
                "datei": self._name(pfad),
                "groesse_byte": stand.st_size,
                "geaendert": _fertig_seit(stand.st_mtime),
            }
            if vorgabe is not None:
                eintrag["regelguete"] = self.mitlesen.lies(pfad, vorgabe)
            laufend.append(eintrag)
        return laufend

    def _vorgabe(self) -> dict[str, Any] | None:
        """Welche Kanäle Soll und Ist sind, von der Plattform. Ohne: kein Mitlesen."""
        try:
            roh = self.speicher.lies(schluessel_vorgabe(self.e.pruefstand))
            return json.loads(roh) if roh else None
        except Exception:
            return None

    def _lebenszeichen(self, jetzt: datetime, bericht: Bericht) -> None:
        wartend = sorted(bericht.wartend, key=lambda w: str(w["fertig_seit"]))
        zeichen = _als_json(
            pruefstand=self.e.pruefstand,
            zeit=jetzt.isoformat(),
            laufend=self._laufend(jetzt),
            wartet_auf_hochladen=len(wartend),
            wartend=wartend[:WARTEND_HOECHSTENS],
            wartet_auf_quittung=len(self.journal.unbestaetigt()),
            lokal_vorhanden=self.journal.lokal_vorhanden(),
            freier_platz_byte=self.freier_platz(),
            aufbewahrung_tage=self.e.aufbewahrung.total_seconds() / 86400,
        )
        try:
            self.speicher.schreibe(f"{LEBENSZEICHEN}/{self.e.pruefstand}.json", zeichen)
        except Exception:
            # Ohne Verbindung fehlt das Lebenszeichen. Genau das soll die Statusseite zeigen.
            return
