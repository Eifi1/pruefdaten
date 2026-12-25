"""Jede Rechenvorschrift an Signalen, deren Ergebnis sich von Hand nachrechnen lässt."""

import numpy as np
import pytest

from feder import KREISE, Feder, alle_regelkreise
from pruefdaten_fachlogik.auswertung import auswerten
from pruefdaten_fachlogik.grundkennwerte import grundkennwerte
from pruefdaten_fachlogik.leistung import arbeit, leistung
from pruefdaten_fachlogik.regelguete import regelguete
from pruefdaten_fachlogik.spektrum import hauptfrequenz
from pruefdaten_fachlogik.steifigkeit import steifigkeit

FEDER = Feder()
S = FEDER.signale()


def test_grundkennwerte() -> None:
    g = grundkennwerte(np.array([3.0, -1.0, 4.0, 2.0]))

    assert (g.minimum, g.maximum, g.mittelwert, g.anzahl_werte) == (-1.0, 4.0, 2.0, 4)
    with pytest.raises(ValueError, match="ohne Werte"):
        grundkennwerte(np.array([]))


def test_regelguete_bei_festem_versatz() -> None:
    soll = S["kraft_soll"]
    r = regelguete(soll, soll + 50.0)

    assert r.mae == pytest.approx(50.0)
    assert r.rmse == pytest.approx(50.0)
    assert r.groesste_abweichung == pytest.approx(50.0)
    assert r.r2 == pytest.approx(1 - 50.0**2 * len(soll) / np.sum(soll**2))


def test_regelguete_der_feder_mit_daempfer() -> None:
    r = regelguete(S["kraft_soll"], S["kraft_ist"])
    kraft = FEDER.daempferkraft  # die Abweichung ist ein Kosinus mit dieser Amplitude

    assert kraft == pytest.approx(300.0)
    assert r.groesste_abweichung == pytest.approx(kraft)
    assert r.rmse == pytest.approx(kraft / np.sqrt(2))
    assert r.mae == pytest.approx(kraft * 2 / np.pi, rel=1e-3)


def test_regelguete_waechst_nicht_mit_der_laenge_der_messdatei() -> None:
    kurz = regelguete(S["kraft_soll"], S["kraft_ist"])
    lang = regelguete(np.tile(S["kraft_soll"], 4), np.tile(S["kraft_ist"], 4))

    assert lang.rmse == pytest.approx(kurz.rmse)
    assert lang.mae == pytest.approx(kurz.mae)
    assert lang.anzahl_werte == 4 * kurz.anzahl_werte


def test_r2_bleibt_leer_bei_konstantem_sollwert() -> None:
    soll = np.full(100, 5000.0)
    r = regelguete(soll, soll + np.linspace(-10, 10, 100))

    assert r.r2 is None
    assert r.groesste_abweichung == pytest.approx(10.0)


def test_regelguete_ist_null_wenn_ist_gleich_soll() -> None:
    r = regelguete(S["kraft_soll"], S["kraft_soll"])

    assert (r.mae, r.rmse, r.groesste_abweichung, r.r2) == (0.0, 0.0, 0.0, 1.0)


def test_regelguete_braucht_gleich_lange_signale() -> None:
    with pytest.raises(ValueError, match="verschieden viele"):
        regelguete(np.zeros(3), np.zeros(4))
    with pytest.raises(ValueError, match="Ohne Werte"):
        regelguete(np.array([]), np.array([]))


def test_arbeit_des_daempfers() -> None:
    p = leistung(S["kraft_ist"], S["geschwindigkeit"])
    je_periode_mj = np.pi * FEDER.daempfung * FEDER.w * FEDER.weg_mm**2

    assert arbeit(p, FEDER.abtastrate_hz) == pytest.approx(FEDER.perioden * je_periode_mj / 1000)


def test_eine_feder_ohne_daempfer_leistet_ueber_ganze_perioden_keine_arbeit() -> None:
    p = leistung(S["kraft_soll"], S["geschwindigkeit"])

    assert arbeit(p, FEDER.abtastrate_hz) == pytest.approx(0.0, abs=1e-9)
    # Die Spitze der Leistung liegt zwischen zwei Abtastwerten, deshalb grob
    assert p.max() == pytest.approx(6000 * FEDER.weg_mm * FEDER.w / 2 / 1000, rel=5e-3)


def test_arbeit_ist_mittlere_leistung_mal_dauer() -> None:
    p = leistung(S["kraft_ist"], S["geschwindigkeit"])
    dauer = len(p) / FEDER.abtastrate_hz

    assert arbeit(p, FEDER.abtastrate_hz) == pytest.approx(grundkennwerte(p).mittelwert * dauer)
    with pytest.raises(ValueError, match="verschieden viele"):
        leistung(np.zeros(3), np.zeros(4))


def test_hauptfrequenz() -> None:
    t = FEDER.zeit

    assert hauptfrequenz(S["kraft_ist"], FEDER.abtastrate_hz) == pytest.approx(2.0)
    gemischt = np.sin(2 * np.pi * 2 * t) + 3 * np.sin(2 * np.pi * 8 * t)
    assert hauptfrequenz(gemischt, FEDER.abtastrate_hz) == pytest.approx(8.0)
    assert hauptfrequenz(np.full(100, 7.0), 100.0) is None
    assert hauptfrequenz(np.array([1.0, 2.0]), 100.0) is None


def test_steifigkeit() -> None:
    assert steifigkeit(S["kraft_ist"], S["weg"]) == pytest.approx(FEDER.steifigkeit)
    assert steifigkeit(S["kraft_ist"], np.zeros(len(S["weg"]))) is None


def test_auswerten_liefert_alle_kennwerte() -> None:
    e = auswerten(S, FEDER.abtastrate_hz)

    assert sorted(e.grund) == [
        "geschwindigkeit",
        "kraft_ist",
        "kraft_soll",
        "leistung",
        "temperatur",
        "weg",
    ]
    assert e.grund["temperatur"].mittelwert == pytest.approx(24.0)
    assert e.zusatz == {("kraft_ist", "hauptfrequenz"): pytest.approx(2.0)}
    assert e.regelguete["kraft"].groesste_abweichung == pytest.approx(300.0)
    assert sorted(e.kollektiv) == ["kraft_ist", "kraft_soll"]  # Soll und Ist werden gezählt
    assert e.datei.dauer_s == 5.0
    assert e.datei.anzahl_schwingspiele == FEDER.perioden
    assert e.datei.steifigkeit_n_je_mm == pytest.approx(25_000.0)
    assert e.datei.arbeit_j == pytest.approx(e.grund["leistung"].mittelwert * e.datei.dauer_s)


def test_fehlt_ein_signal_fehlen_seine_kennwerte() -> None:
    ohne = {k: v for k, v in S.items() if k != "geschwindigkeit"}
    e = auswerten(ohne, FEDER.abtastrate_hz)

    assert "leistung" not in e.grund
    assert e.datei.arbeit_j is None
    assert e.datei.steifigkeit_n_je_mm is not None  # braucht nur Kraft und Weg

    nur_temperatur = auswerten({"temperatur": S["temperatur"]}, FEDER.abtastrate_hz)
    assert nur_temperatur.regelguete == {}
    assert nur_temperatur.kollektiv == {}
    assert nur_temperatur.zusatz == {}
    assert nur_temperatur.datei.anzahl_schwingspiele is None


def test_konstante_kraft_hat_keine_hauptfrequenz() -> None:
    ruhe = {"kraft_ist": np.full(200, 100.0), "kraft_soll": np.full(200, 100.0)}
    e = auswerten(ruhe, 100.0)

    assert e.zusatz == {}
    assert e.datei.anzahl_schwingspiele == 0
    assert e.regelguete["kraft"].r2 is None


def test_unbekannte_signale_werden_uebergangen() -> None:
    mit_fremden = {**S, "zeit": FEDER.zeit, "schwingspiel": FEDER.zeit}
    e = auswerten(mit_fremden, FEDER.abtastrate_hz)

    assert "zeit" not in e.grund
    assert "schwingspiel" not in e.grund


def test_auswerten_weist_unbrauchbare_eingaben_zurueck() -> None:
    with pytest.raises(ValueError, match="Verzeichnis"):
        auswerten({"zeit": FEDER.zeit}, FEDER.abtastrate_hz)
    with pytest.raises(ValueError, match="verschieden viele"):
        auswerten({"kraft_ist": np.zeros(10), "weg": np.zeros(11)}, 100.0)


@pytest.mark.parametrize("name", sorted(KREISE))
def test_regelguete_jedes_regelkreises_von_hand(name: str) -> None:
    k = KREISE[name]
    r = auswerten(alle_regelkreise(), 200.0).regelguete[name]

    assert r.rmse == pytest.approx(k.abweichung / np.sqrt(2))
    assert r.groesste_abweichung == pytest.approx(k.abweichung)
    assert r.r2 == pytest.approx(1 - (k.abweichung / k.amplitude) ** 2)


def test_auch_drehmoment_und_druck_haben_ein_kollektiv() -> None:
    e = auswerten(alle_regelkreise(perioden=10), 200.0)

    assert sorted(e.kollektiv) == ["drehmoment_ist", "drehmoment_soll", "druck_ist", "druck_soll"]
    assert {k.summe for k in e.kollektiv.values()} == {10}  # eines je Periode
    assert all(k.ausserhalb == 0 for k in e.kollektiv.values())
