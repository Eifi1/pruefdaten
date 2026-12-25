"""Was ein Prüfstand mit mehreren Regelkreisen misst.

Geregelt sind Weg, Drehmoment, Innendruck und das Klima in der Kammer, die Kraft ist nur
gemessen: Sie folgt aus dem Weg und der Steifigkeit des Prüflings. Weg, Drehmoment und Druck
schwingen mit der Lastfrequenz. Temperatur und Feuchte durchlaufen je Lastzyklus ein ganzes
Profil, stark gerafft gegenüber einer echten Klimakammer.

Alle Werte sind erfunden.
"""

import numpy as np

from pruefdaten_simulation.modell import STEIFIGKEIT_N_JE_MM, Dauerlauf, Feld

DREHMOMENT_NM = 400.0
DRUCK_BAR = (100.0, 80.0)  # Mittelwert und Amplitude
TEMPERATUR_C = (40.0, 30.0)
FEUCHTE_PROZENT = (60.0, 25.0)


def mehrgroessen(
    d: Dauerlauf, nr: int, abtastrate_hz: int, rng: np.random.Generator, regelfehler: float = 0.0
) -> dict[str, Feld]:
    """Die Signale des Lastzyklus nr. regelfehler wirkt wie in signale() auf alle Regler."""
    n = int(d.dauer_s * abtastrate_hz)
    zeit = np.arange(n) / abtastrate_hz
    last = 2 * np.pi * d.frequenz_hz * zeit
    klima = 2 * np.pi * zeit / d.dauer_s

    def kreis(winkel: Feld, mittel: float, amplitude: float, rauschen: float) -> tuple[Feld, Feld]:
        """Soll und Ist. Der Regler hinkt etwas nach und erreicht die Amplitude nicht ganz."""
        soll = mittel + amplitude * np.sin(winkel)
        ist = mittel + (0.99 - regelfehler) * amplitude * np.sin(winkel - 0.03 - 3 * regelfehler)
        return soll, ist + rng.normal(0, rauschen * amplitude, n)

    weg_soll, weg = kreis(last, 0.0, d.lastamplitude_n / STEIFIGKEIT_N_JE_MM, 0.005)
    drehmoment_soll, drehmoment_ist = kreis(last, 0.0, DREHMOMENT_NM, 0.005)
    druck_soll, druck_ist = kreis(last, *DRUCK_BAR, 0.005)
    temperatur_soll, temperatur = kreis(klima, *TEMPERATUR_C, 0.003)
    feuchte_soll, feuchte_ist = kreis(klima + np.pi / 2, *FEUCHTE_PROZENT, 0.005)

    # Der Prüfling altert: Bei gleichem Weg braucht es immer weniger Kraft
    steifigkeit = STEIFIGKEIT_N_JE_MM * (1 - 0.2 * d.fortschritt(nr))
    kraft_ist = steifigkeit * weg + rng.normal(0, 0.005 * d.lastamplitude_n, n)
    return {
        "zeit": zeit,
        "weg_soll": weg_soll,
        "weg": weg,
        "kraft_ist": kraft_ist,
        "drehmoment_soll": drehmoment_soll,
        "drehmoment_ist": drehmoment_ist,
        "druck_soll": druck_soll,
        "druck_ist": druck_ist,
        "temperatur_soll": temperatur_soll,
        "temperatur": temperatur,
        "feuchte_soll": feuchte_soll,
        "feuchte_ist": feuchte_ist,
    }
