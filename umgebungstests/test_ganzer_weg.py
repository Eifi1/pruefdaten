"""Der ganze Weg einer Messdatei, mit allen fünf Störfällen des simulierten Prüfstands.

  Prüfstand schreibt -> Übergabedienst lädt hoch -> Speicher meldet -> Eingang verbucht
  und quittiert -> Auswertung -> Freigabe -> Sicht für das Labor -> Messrechner holt die
  Quittung ab und löscht -> sein Bericht kommt in die Buchführung

Der Speicher meldet an den Empfänger der Tests. Der Test reicht jede Meldung unverändert
an den Eingang weiter, der hier mit der Datenbank des Tests läuft.
"""

import functools
import json
import os
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from umgebungstests.hilfen import Messrechner, Sitzungen, fassungen

from pruefdaten_datenbank.modelle import Bericht, Datei, Fassung, Pruefstand
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform.eingang import anwendung
from pruefdaten_plattform.freigabe import gib_frei
from pruefdaten_plattform.rueckweg import verbuche_bericht
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import offene, verarbeite_alle
from pruefdaten_plattform.verbuchen import abgleich, verbuche
from pruefdaten_simulation.generator import dauerlaeufe, zufall
from pruefdaten_simulation.schreiber import schreibe_fremd, schreibe_lastzyklus

P1, P2, P3, *_ = dauerlaeufe(gesamt=20)
EMPFAENGER = os.environ.get("EREIGNIS_EMPFAENGER", "http://localhost:9010")


class Zustellung:
    """Reicht die Meldungen des Speichers zu einem Bucket an den Eingang weiter, jede einmal."""

    def __init__(self, eingang: TestClient, bucket: str) -> None:
        self.eingang = eingang
        self.bucket = bucket
        self.zugestellt = 0
        self.verbucht: list[str] = []
        self.berichte: list[str] = []

    def _meldungen(self) -> list[dict[str, Any]]:
        with urllib.request.urlopen(f"{EMPFAENGER}/ereignisse", timeout=5) as antwort:
            alle: list[dict[str, Any]] = json.load(antwort)
        return [
            m
            for m in alle
            if any(e["s3"]["bucket"]["name"] == self.bucket for e in m.get("Records", []))
        ]

    def reiche_weiter(self) -> None:
        meldungen = self._meldungen()
        for meldung in meldungen[self.zugestellt :]:
            antwort = self.eingang.post("/ereignis", json=meldung)
            assert antwort.status_code == 200
            self.verbucht += antwort.json()["verbucht"]
            self.berichte += antwort.json()["berichte"]
        self.zugestellt = len(meldungen)

    def warte_auf(self, anzahl: int) -> None:
        """Wartet, bis der Speicher so viele weitere Messdateien gemeldet hat."""
        ziel = len(self.verbucht) + anzahl
        frist = time.monotonic() + 30
        while len(self.verbucht) < ziel and time.monotonic() < frist:
            self.reiche_weiter()
            time.sleep(0.2)
        assert len(self.verbucht) == ziel, "Der Speicher hat nicht alle Dateien gemeldet"

    def warte_auf_berichte(self, im_speicher: set[str]) -> None:
        """Wartet, bis jeder dieser Berichte des Übergabedienstes gemeldet und verbucht ist."""
        frist = time.monotonic() + 30
        while not im_speicher <= set(self.berichte) and time.monotonic() < frist:
            self.reiche_weiter()
            time.sleep(0.2)
        assert im_speicher <= set(self.berichte), "Der Speicher hat nicht alle Berichte gemeldet"


def test_vom_pruefstand_bis_zur_sicht_fuer_das_labor(
    sitzungen: Sitzungen, speicher: S3Speicher, bucket: str, messrechner: Messrechner
) -> None:
    eingang = TestClient(
        anwendung(
            bucket,
            functools.partial(verbuche, sitzungen, speicher),
            functools.partial(verbuche_bericht, sitzungen, speicher),
        )
    )
    zustellung = Zustellung(eingang, bucket)
    rechner = {name: messrechner(name) for name in ("P1", "P2", "P3", "P4")}

    quittiert: dict[str, list[str]] = {name: [] for name in rechner}

    def uebergib() -> dict[str, list[str]]:
        """Ein Durchlauf auf jedem Messrechner: hochladen und Quittungen abholen."""
        berichte = {name: dienst.durchlauf() for name, dienst in rechner.items()}
        assert all(b.fehler == {} for b in berichte.values())
        for name, bericht in berichte.items():
            quittiert[name] += bericht.bestaetigt
        return {name: b.hochgeladen for name, b in berichte.items()}

    # --- Die Prüfstände schreiben je zwei Lastzyklen, dazu drei Störfälle ---------------
    for d in (P1, P2, P3):
        for nr in (1, 2):
            schreibe_lastzyklus(d, nr, rechner[d.pruefstand].e.ordner, zufall(1, d, nr))
    # Störfall «abbruch»: P1 bricht den dritten Lastzyklus ab
    abgebrochen = schreibe_lastzyklus(
        P1, 3, rechner["P1"].e.ordner, zufall(1, P1, 3), abbruch_nach=2
    )
    # Störfall «kanal-fehlt»: P3 misst den dritten Lastzyklus ohne Temperatur
    schreibe_lastzyklus(
        P3, 3, rechner["P3"].e.ordner, zufall(1, P3, 3), ohne=frozenset({"temperatur"})
    )
    # Störfall «unbekannt»: Auf P4 läuft ein Messprogramm, das keine Regel kennt
    schreibe_fremd(rechner["P4"].e.ordner, np.random.default_rng(4))

    hochgeladen = uebergib()
    assert {name: len(dateien) for name, dateien in hochgeladen.items()} == {
        "P1": 2,  # die abgebrochene Datei bleibt auf dem Messrechner
        "P2": 2,
        "P3": 3,
        "P4": 1,
    }
    zustellung.warte_auf(8)
    lauf = verarbeite_alle(sitzungen, speicher, offene(sitzungen))
    assert (len(lauf.geprueft), len(lauf.quarantaene), lauf.fehler) == (7, 1, {})

    # --- Zwei weitere Störfälle auf schon übergebene Dateien -----------------------------
    # Störfall «nachlieferung»: P2 schreibt den ersten Lastzyklus mit anderem Inhalt neu
    schreibe_lastzyklus(P2, 1, rechner["P2"].e.ordner, zufall(1, P2, 1, variante=1))
    # Störfall «doppelt»: P3 schreibt den ersten Lastzyklus mit gleichem Inhalt noch einmal
    schreibe_lastzyklus(P3, 1, rechner["P3"].e.ordner, zufall(1, P3, 1))

    assert uebergib() == {"P1": [], "P2": ["P2-V001_0001.tdms"], "P3": [], "P4": []}
    zustellung.warte_auf(1)
    lauf = verarbeite_alle(sitzungen, speicher, offene(sitzungen))
    assert (len(lauf.geprueft), lauf.quarantaene, lauf.fehler) == (1, {}, {})

    # --- Buchführung ---------------------------------------------------------------------
    with sitzungen() as sitzung:
        gebucht = sitzung.execute(
            select(Pruefstand.name, Datei.status, Datei.schluessel, Datei.quarantaene_grund)
            .join(Pruefstand, Pruefstand.id == Datei.pruefstand_id)
            .order_by(Datei.schluessel)
        ).all()
    assert [(z.name, z.status) for z in gebucht] == [
        *[("P1", "geprueft")] * 2,
        *[("P2", "geprueft")] * 2,
        *[("P3", "geprueft")] * 3,
        ("P4", "quarantaene"),
    ]
    assert gebucht[-1].quarantaene_grund == "Keine Regel passt auf die Datei (Gruppen: Log)"
    assert not any(abgebrochen.name in z.schluessel for z in gebucht)
    je_datei = {z.schluessel: len(fassungen(sitzungen, z.schluessel)) for z in gebucht}
    nachgeliefert = next(s for s in je_datei if s.endswith("P2-V001_0001.tdms"))
    assert je_datei == {s: 2 if s == nachgeliefert else 1 for s in je_datei}
    # Der Abgleich findet nichts mehr: Speicher und Buchführung stimmen überein
    bericht = abgleich(sitzungen, speicher)
    assert (bericht.nachverbucht, bericht.nachquittiert, bericht.fehlt_im_speicher) == ([], [], [])

    # --- Sicht für das Labor -------------------------------------------------------------
    abfrage = text(
        "SELECT pruefstand, lastzyklus, fassung, signal, kennwert, wert "
        "FROM kennwerte.sicht_kennwerte ORDER BY pruefstand, lastzyklus"
    )
    with sitzungen() as sitzung:
        assert sitzung.execute(abfrage).all() == []  # noch nichts freigegeben
    gib_frei(sitzungen, VERSION, "Fachverantwortung")
    with sitzungen() as sitzung:
        kennwerte = sitzung.execute(abfrage).all()
        kollektiv = sitzung.execute(
            text(
                "SELECT versuch, sum(anzahl_schwingspiele) AS summe "
                "FROM kennwerte.sicht_kollektiv WHERE signal = 'kraft_ist' GROUP BY versuch"
            )
        ).all()
    lastzyklen = {(z.pruefstand, z.lastzyklus): z.fassung for z in kennwerte}
    assert lastzyklen == {
        ("P1", 1): 1,
        ("P1", 2): 1,
        ("P2", 1): 2,  # die Nachlieferung gilt
        ("P2", 2): 1,
        ("P3", 1): 1,
        ("P3", 2): 1,
        ("P3", 3): 1,
    }
    signale_p3 = {
        nr: {z.signal for z in kennwerte if (z.pruefstand, z.lastzyklus) == ("P3", nr)}
        for nr in (2, 3)
    }
    assert signale_p3[2] - signale_p3[3] == {"temperatur"}
    # Die Kollektive der Lastzyklen eines Dauerlaufs lassen sich zusammenzählen
    assert {z.versuch: z.summe for z in kollektiv} == {
        d.versuch: n * round(d.dauer_s * d.frequenz_hz) for d, n in ((P1, 2), (P2, 2), (P3, 3))
    }

    # --- Zurück auf dem Messrechner ------------------------------------------------------
    assert uebergib() == {"P1": [], "P2": [], "P3": [], "P4": []}
    assert {name: len(dateien) for name, dateien in quittiert.items()} == {
        "P1": 2,
        "P2": 3,  # beide Fassungen des ersten Lastzyklus und der zweite
        "P3": 3,
        "P4": 1,  # auch die Datei in der Quarantäne liegt sicher im Speicher
    }
    assert all(dienst.journal.unbestaetigt() == [] for dienst in rechner.values())
    in_drei_wochen = datetime.now(UTC) + timedelta(days=21)
    geloescht = {
        name: dienst.durchlauf(in_drei_wochen).geloescht for name, dienst in rechner.items()
    }
    assert sorted(geloescht["P2"]) == ["P2-V001_0001.tdms", "P2-V001_0002.tdms"]
    assert abgebrochen.exists()  # nie übergeben, also nie gelöscht

    # --- Der Rückweg in der Buchführung ---------------------------------------------------
    zustellung.warte_auf_berichte(speicher.schluessel("berichte/"))
    with sitzungen() as sitzung:
        gueltige = sitzung.execute(
            select(
                Fassung.fertig_am,
                Fassung.eingegangen_am,
                Fassung.abgeholt_am,
                Fassung.lokal_geloescht_am,
                Fassung.lokal_geloescht_grund,
            )
            .join(Datei, Fassung.datei_id == Datei.id)
            .where(
                Fassung.nummer
                == select(func.max(Fassung.nummer))
                .where(Fassung.datei_id == Datei.id)
                .correlate(Datei)
                .scalar_subquery()
            )
        ).all()
        berichte = sitzung.scalars(select(Bericht)).all()
    assert len(gueltige) == 8
    # Fertig auf dem Messrechner, verbucht, abgeholt, lokal gelöscht: in dieser Reihenfolge
    assert all(
        z.fertig_am < z.eingegangen_am < z.abgeholt_am < z.lokal_geloescht_am for z in gueltige
    )
    assert {z.lokal_geloescht_grund for z in gueltige} == {"frist"}
    assert sum(b.unbekannt for b in berichte) == 0
    # Was der Eingang verbucht hat, holt der Abgleich nicht noch einmal
    assert abgleich(sitzungen, speicher).berichte == []
