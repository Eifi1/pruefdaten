"""Die Tabellen im Anhang des Prüfberichts, als CSV zum Nachrechnen.

Geschrieben für Excel mit Schweizer Einstellungen und für jedes Programm, das CSV liest:
Strichpunkt als Trenner, Punkt als Dezimalzeichen, UTF-8 mit Kennung am Anfang. Zahlen
stehen mit allen Stellen da, nicht gerundet wie im Bericht.
"""

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from pruefdaten_plattform.pruefbericht.setzen import ORTSZEIT

type Zelle = str | int | float | datetime | None


@dataclass(frozen=True)
class Tabelle:
    datei: str
    inhalt: str
    kopf: tuple[str, ...]
    zeilen: Sequence[Sequence[Zelle]]


def _zelle(wert: Zelle) -> str | int | float:
    if wert is None:
        return ""
    if isinstance(wert, datetime):
        return wert.astimezone(ORTSZEIT).isoformat(sep=" ", timespec="seconds")
    if isinstance(wert, str) and wert.startswith(("=", "+", "-", "@", "\t", "\r")):
        # Excel nähme das sonst als Formel, und der Text kommt aus fremden Dateien
        return f"'{wert}"
    return wert


def als_csv(tabelle: Tabelle) -> bytes:
    ausgabe = io.StringIO()
    schreiber = csv.writer(ausgabe, delimiter=";", lineterminator="\r\n")
    schreiber.writerow(tabelle.kopf)
    schreiber.writerows([_zelle(w) for w in zeile] for zeile in tabelle.zeilen)
    return ausgabe.getvalue().encode("utf-8-sig")


# Datei, Inhalt, Kopf und Abfrage. Gelesen werden wie im Bericht die Sichten des Labors.
_TABELLEN = (
    (
        "kennwerte.csv",
        "Alle Kennwerte je Lastzyklus und Signal",
        ("Lastzyklus", "Signal", "Messgrösse", "Kennwert", "Wert", "Einheit"),
        "SELECT lastzyklus, signal, messgroesse, kennwert, wert, einheit "
        "FROM kennwerte.sicht_kennwerte WHERE versuch_id = :versuch "
        "ORDER BY lastzyklus, datei_id, signal, kennwert",
    ),
    (
        "kollektiv.csv",
        "Gezählte Schwingspiele je Lastzyklus und Klasse",
        (
            "Lastzyklus",
            "Signal",
            "Fassung der Klassengrenzen",
            "Von",
            "Nach",
            "Schwingbreite",
            "Mittelwert",
            "Einheit",
            "Schwingspiele",
        ),
        "SELECT lastzyklus, signal, grenzen_fassung, von, nach, schwingbreite, mittelwert, "
        "einheit, anzahl_schwingspiele "
        "FROM kennwerte.sicht_kollektiv WHERE versuch_id = :versuch "
        "ORDER BY lastzyklus, datei_id, signal, grenzen_fassung, klasse_von, klasse_nach",
    ),
    (
        "lastzyklen.csv",
        "Die Messdatei je Lastzyklus, mit Fassung, Rechenvorschrift, Steifigkeit und Arbeit",
        (
            "Lastzyklus",
            "Messdatei",
            "Fassung",
            "Rechenvorschrift",
            "Start",
            "Dauer in s",
            "Abtastrate in Hz",
            "Schwingspiele",
            "Steifigkeit in N/mm",
            "Arbeit in J",
        ),
        "SELECT m.lastzyklus, regexp_replace(d.schluessel, '^.*/', ''), m.fassung, m.version, "
        "m.startzeit, m.dauer_s, m.abtastrate_hz, m.anzahl_schwingspiele, "
        "m.steifigkeit_n_je_mm, m.arbeit_j "
        "FROM kennwerte.sicht_messdatei m JOIN buch.datei d ON d.id = m.datei_id "
        "WHERE m.versuch_id = :versuch ORDER BY m.lastzyklus, m.datei_id",
    ),
    (
        "regelguete.csv",
        "Regelgüte je Lastzyklus und Regelkreis",
        (
            "Lastzyklus",
            "Regelkreis",
            "R²",
            "RMSE",
            "MAE",
            "Grösste Abweichung",
            "Einheit",
            "Messwerte",
        ),
        "SELECT lastzyklus, regelkreis, r2, rmse, mae, groesste_abweichung, einheit, "
        "anzahl_werte FROM kennwerte.sicht_regelguete WHERE versuch_id = :versuch "
        "ORDER BY lastzyklus, datei_id, regelkreis",
    ),
)


def tabellen(sitzung: Session, versuch_id: int) -> list[Tabelle]:
    """Die Tabellen in alphabetischer Folge, so verlangt es das Verzeichnis im PDF."""
    return [
        Tabelle(
            datei,
            inhalt,
            kopf,
            [tuple(z) for z in sitzung.execute(text(abfrage), {"versuch": versuch_id})],
        )
        for datei, inhalt, kopf, abfrage in _TABELLEN
    ]
