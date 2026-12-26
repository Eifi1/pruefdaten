"""Ein Durchlauf des Übergabedienstes.

  1. Fertige Dateien mit Prüfsumme hochladen
  2. Quittungen der Plattform abholen
  3. Quittierte Dateien nach der Frist lokal löschen, bei Platzmangel früher
  4. Liegen gebliebene vorläufige Dateien melden
  5. Entscheide des Labors zu gemeldeten Dateien ausführen
  6. Berichten, was abgeholt und gelöscht ist
  7. Lebenszeichen hinterlassen

Gelöscht wird nur, was quittiert ist und noch denselben Inhalt hat wie beim Hochladen.

Eine Datei, die sich nicht lesen oder löschen lässt, etwa weil ein anderes Programm sie
gesperrt hält, hält die anderen nicht auf. Scheitert ein ganzer Schritt, laufen die übrigen
trotzdem, vor allem das Lebenszeichen. Der nächste Durchlauf versucht alles wieder.
"""

import hashlib
import json
import logging
import os
import shutil
from collections.abc import Callable
from contextlib import suppress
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
from pruefdaten_agent.bericht import Bericht, fertig_seit, text_zu
from pruefdaten_agent.einstellung import Einstellung
from pruefdaten_agent.journal import FRIST, PLATZMANGEL, Eintrag, Journal
from pruefdaten_agent.mitlesen import Mitlesen
from pruefdaten_agent.speicher import Speicher

log = logging.getLogger(__name__)


def sha256(pfad: Path) -> str:
    summe = hashlib.sha256()
    with pfad.open("rb") as datei:
        while stueck := datei.read(1024 * 1024):
            summe.update(stueck)
    return summe.hexdigest()


def _als_json(**werte: object) -> bytes:
    return json.dumps(werte, ensure_ascii=False, indent=1).encode()


def letzte_aenderung(geaendert: float) -> datetime:
    return datetime.fromtimestamp(geaendert, UTC)


def _gilt_fuer(entscheid: dict[str, Any], geaendert: float) -> bool:
    """Ob das Labor genau über diesen Stand der Datei entschieden hat."""
    genannt = entscheid.get("letzte_aenderung")
    return genannt is not None and datetime.fromisoformat(genannt) == letzte_aenderung(geaendert)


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
        schritte = {
            "Hochladen": self._hochladen,
            "Quittungen": self._quittungen,
            "Löschen": self._loeschen,
            "Liegen gebliebene melden": self._vorlaeufige_melden,
            "Entscheide": self._entscheide,
            "Bericht": self._berichten,
            "Lebenszeichen": self._lebenszeichen,
        }
        for name, schritt in schritte.items():
            try:
                schritt(jetzt, bericht)
            except Exception as fehler:
                log.exception("Schritt «%s» gescheitert", name)
                bericht.fehler[f"Schritt {name}"] = text_zu(fehler)
        return bericht

    # --- 1. Hochladen --------------------------------------------------------------------

    def _dateien(self, muster: str) -> list[tuple[Path, os.stat_result]]:
        """Die Dateien zum Muster und ihr Stand.

        Das Messprogramm kann eine zwischen dem Auflisten und dem Ansehen fertig umbenennen.
        Dann fehlt sie hier, und der nächste Durchlauf findet sie unter ihrem Namen.
        """
        dateien = []
        for pfad in sorted(self.e.ordner.rglob(muster)):
            with suppress(FileNotFoundError):
                if pfad.is_file():
                    dateien.append((pfad, pfad.stat()))
        return dateien

    def _fertige_dateien(self, jetzt: datetime) -> list[tuple[Path, os.stat_result]]:
        dateien = self._dateien(self.e.muster)
        if self.e.wartefrist is None:
            return dateien
        grenze = (jetzt - self.e.wartefrist).timestamp()
        return [(pfad, stand) for pfad, stand in dateien if stand.st_mtime <= grenze]

    def _vorlaeufige(self) -> list[tuple[Path, os.stat_result]]:
        return self._dateien(self.e.muster + VORLAEUFIG)

    def _name(self, pfad: Path) -> str:
        return pfad.relative_to(self.e.ordner).as_posix()

    def _neuer_schluessel(self, name: str, geaendert: float) -> str:
        tag = datetime.fromtimestamp(geaendert, UTC)
        return f"{ROHDATEN}/{self.e.pruefstand}/{tag:%Y/%m/%d}/{name}"

    def _hochladen(self, jetzt: datetime, bericht: Bericht) -> None:
        for pfad, stand in self._fertige_dateien(jetzt):
            name = self._name(pfad)
            bekannt = self.journal.letzter(name)
            unveraendert = (
                bekannt is not None
                and bekannt.geloescht_am is None
                and (bekannt.groesse, bekannt.geaendert_ns) == (stand.st_size, stand.st_mtime_ns)
            )
            if unveraendert:
                continue
            try:
                summe = sha256(pfad)
            except OSError as fehler:
                bericht.wartet(name, stand, fehler)
                continue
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
                    schluessel, pfad, summe, {FERTIG_SEIT: fertig_seit(stand.st_mtime)}
                )
            except Exception as fehler:
                bericht.wartet(name, stand, fehler)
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
                passt = roh is not None and json.loads(roh).get("sha256") == eintrag.sha256
            except Exception as fehler:
                bericht.fehler[eintrag.datei] = text_zu(fehler)
                continue
            if passt:
                self.journal.bestaetige(eintrag, jetzt)
                bericht.bestaetigt.append(eintrag.datei)

    # --- 3. Löschen ----------------------------------------------------------------------

    def _warum_loeschen(self, eintrag: Eintrag, jetzt: datetime) -> str | None:
        """Der Grund, die Datei jetzt zu löschen, oder None. Liest die Datei nicht."""
        if eintrag.bestaetigt_am is None or eintrag.geloescht_am is not None:
            return None
        if jetzt - eintrag.bestaetigt_am >= self.e.aufbewahrung:
            return FRIST
        return PLATZMANGEL if self.freier_platz() < self.e.mindestens_frei_byte else None

    def _loeschen(self, jetzt: datetime, bericht: Bericht) -> None:
        for eintrag in self.journal.juengste():  # die älteste Quittung zuerst
            try:
                grund = self._warum_loeschen(eintrag, jetzt)
                if grund is None:
                    continue
                # Erst jetzt die Prüfsumme: Sie liest die ganze Datei, und in jedem Durchlauf
                # warten Tausende auf ihre Frist
                pfad = self.e.ordner / eintrag.datei
                if not pfad.is_file() or sha256(pfad) != eintrag.sha256:
                    continue
                pfad.unlink()
            except OSError as fehler:
                bericht.fehler[eintrag.datei] = text_zu(fehler)
                continue
            self.journal.geloescht(eintrag, jetzt, grund)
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
                letzte_aenderung=letzte_aenderung(stand.st_mtime).isoformat(),
                gemeldet_am=jetzt.isoformat(),
            )
            try:
                self.speicher.schreibe(schluessel_meldung(self.e.pruefstand, name), meldung)
            except Exception as fehler:
                bericht.fehler[name] = text_zu(fehler)
                continue
            self.journal.gemeldet(name, stand.st_mtime_ns, jetzt)
            bericht.gemeldet.append(name)

    # --- 5. Entscheide des Labors --------------------------------------------------------

    def _entscheide(self, jetzt: datetime, bericht: Bericht) -> None:
        """Führt aus, was das Labor zu einer gemeldeten Datei entschieden hat.

        Übergeben: Die Datei geht unter ihrem endgültigen Namen in den Speicher, mit dem
        Merkmal «abgebrochen». Gelöscht wird sie danach wie jede andere, also erst nach
        Quittung und Frist. Verwerfen: Die Datei wird lokal gelöscht.

        Ein Entscheid gilt nur für die Datei, die das Labor vor sich hatte: Er nennt ihre
        letzte Änderung. Bricht dieselbe Messung noch einmal ab, liegt unter demselben Namen
        eine neue Datei, und der alte Entscheid geht sie nichts an.
        """
        for pfad, stand in self._vorlaeufige():
            name = self._name(pfad)
            if not self.journal.schon_gemeldet(name, stand.st_mtime_ns):
                continue  # nicht gemeldet oder seither geändert: Der Lauf lebt vielleicht noch
            bekannt = self.journal.letzter(name)
            if bekannt is not None and bekannt.geaendert_ns == stand.st_mtime_ns:
                continue  # schon übergeben, wartet auf Quittung und Frist
            try:
                roh = self.speicher.lies(schluessel_entscheid(self.e.pruefstand, name))
                if roh is None:
                    continue
                entscheid = json.loads(roh)
                if not _gilt_fuer(entscheid, stand.st_mtime):
                    continue
                art = entscheid.get("entscheid")
                if art == UEBERGEBEN:
                    summe = sha256(pfad)
                    schluessel = (
                        bekannt.schluessel
                        if bekannt
                        else self._neuer_schluessel(name.removesuffix(VORLAEUFIG), stand.st_mtime)
                    )
                    fassung = self.speicher.lege_ab(
                        schluessel,
                        pfad,
                        summe,
                        {ABGEBROCHEN: "ja", FERTIG_SEIT: fertig_seit(stand.st_mtime)},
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
                bericht.fehler[name] = text_zu(fehler)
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
            bericht.fehler["bericht"] = text_zu(fehler)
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
                "geaendert": fertig_seit(stand.st_mtime),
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
        except Exception as fehler:
            log.warning("Vorgabe zum Mitlesen nicht lesbar: %s", text_zu(fehler))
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
        except Exception as fehler:
            # Ohne Verbindung fehlt das Lebenszeichen. Genau das soll die Statusseite zeigen.
            log.warning("Lebenszeichen nicht hinterlassen: %s", text_zu(fehler))
