"""Was sich an der Steuerung ohne Datenbank und Speicher prüfen lässt."""

import dagster as dg

from pruefdaten_plattform.verarbeiten import Wartend
from pruefdaten_steuerung.definitionen import (
    WIEDERHOLUNGEN,
    abgleich_alle_15_minuten,
    anforderung,
    defs,
    verarbeiten,
    verarbeiten_auftrag,
)

WARTEND = Wartend(datei_id=7, schluessel="rohdaten/P1/2026/03/04/a.tdms", fassung=2, anstoss=31)


def test_definitionen_lassen_sich_laden() -> None:
    dg.Definitions.validate_loadable(defs)

    assert {auftrag.name for auftrag in defs.resolve_all_job_defs()} == {
        "verarbeiten",
        "abgleichen",
        "neuberechnung",
        "pruefberichte",
        "fe_rechnen",
    }


def test_anforderung_passt_zum_auftrag() -> None:
    a = anforderung(WARTEND)

    assert dg.validate_run_config(verarbeiten, a.run_config)
    assert a.tags == {"datei": "7", "fassung": "2", "schluessel": WARTEND.schluessel}


def test_derselbe_anstoss_ist_derselbe_lauf() -> None:
    """Dagster startet zu einem Schlüssel nur einen Lauf, auch wenn der Sensor ihn oft nennt."""
    nachlieferung = Wartend(7, WARTEND.schluessel, fassung=3, anstoss=40)
    erneut_angestossen = Wartend(7, WARTEND.schluessel, fassung=2, anstoss=45)

    assert anforderung(WARTEND).run_key == anforderung(WARTEND).run_key
    assert anforderung(nachlieferung).run_key != anforderung(WARTEND).run_key
    assert anforderung(erneut_angestossen).run_key != anforderung(WARTEND).run_key


def test_technische_fehler_werden_mit_wachsender_pause_wiederholt() -> None:
    regel = verarbeiten_auftrag(pause_s=30).op_retry_policy

    assert regel is not None
    assert (regel.max_retries, regel.delay, regel.backoff) == (
        WIEDERHOLUNGEN,
        30,
        dg.Backoff.EXPONENTIAL,
    )


def test_abgleich_laeuft_von_selbst() -> None:
    assert abgleich_alle_15_minuten.cron_schedule == "*/15 * * * *"
    assert abgleich_alle_15_minuten.default_status == dg.DefaultScheduleStatus.RUNNING
