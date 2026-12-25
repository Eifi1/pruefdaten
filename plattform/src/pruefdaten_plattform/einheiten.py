"""Umrechnung in die Einheiten des Verzeichnisses.

Je Messgrösse gilt in der Datenbank eine Einheit. Was eine Datei in einer anderen Einheit
liefert, wird hier umgerechnet. Die Tabelle ist Daten, kein Code: Eine neue Schreibweise
ist ein neuer Eintrag. Eine Einheit, die hier fehlt, wird nicht geraten.
"""

from pruefdaten_fachlogik import Feld

# Messgrösse -> Einheit in der Datei -> (Faktor, Versatz)
# Wert in der Einheit des Verzeichnisses = Wert aus der Datei * Faktor + Versatz
UMRECHNUNG: dict[str, dict[str, tuple[float, float]]] = {
    "Kraft": {"N": (1.0, 0.0), "kN": (1000.0, 0.0)},
    "Weg": {"mm": (1.0, 0.0), "m": (1000.0, 0.0), "µm": (0.001, 0.0), "um": (0.001, 0.0)},
    "Geschwindigkeit": {"mm/s": (1.0, 0.0), "m/s": (1000.0, 0.0)},
    "Temperatur": {"°C": (1.0, 0.0), "degC": (1.0, 0.0), "C": (1.0, 0.0), "K": (1.0, -273.15)},
    "Drehmoment": {"Nm": (1.0, 0.0), "N·m": (1.0, 0.0), "kNm": (1000.0, 0.0)},
    "Druck": {"bar": (1.0, 0.0), "MPa": (10.0, 0.0), "kPa": (0.01, 0.0), "Pa": (1e-5, 0.0)},
    "Feuchte": {"%": (1.0, 0.0), "%RH": (1.0, 0.0), "% r.F.": (1.0, 0.0)},
}


def rechne_um(werte: Feld, messgroesse: str, einheit: str) -> Feld:
    """Die Werte in der Einheit des Verzeichnisses. Unbekannte Einheit: ValueError."""
    bekannt = UMRECHNUNG.get(messgroesse, {})
    if einheit not in bekannt:
        raise ValueError(
            f"Die Einheit «{einheit}» ist für {messgroesse} nicht bekannt "
            f"(bekannt: {', '.join(bekannt) or 'keine'})"
        )
    faktor, versatz = bekannt[einheit]
    if (faktor, versatz) == (1.0, 0.0):
        return werte
    return werte * faktor + versatz
