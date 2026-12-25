"""Die Mittelwerte je Lastzyklus, deren Verlauf der Prüfbericht zeigt."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from pruefdaten_fachlogik.verzeichnis import NACH_SIGNAL

GEZEIGT = {
    "druck_ist": "Mittlerer Druck",
    "temperatur": "Mittlere Temperatur",
    "feuchte_ist": "Mittlere Feuchte",
}


def mittelwerte(
    sitzung: Session, versuch_id: int
) -> list[tuple[str, str, list[tuple[int, float]]]]:
    """Name, Einheit und Punkte (Lastzyklus, Wert). Was nicht gemessen ist, hat keine Punkte."""
    zeilen = sitzung.execute(
        text(
            "SELECT signal, lastzyklus, wert FROM kennwerte.sicht_kennwerte "
            "WHERE versuch_id = :versuch AND kennwert = 'mittelwert' "
            "AND lastzyklus IS NOT NULL ORDER BY lastzyklus, datei_id"
        ),
        {"versuch": versuch_id},
    ).all()
    return [
        (
            name,
            NACH_SIGNAL[signal].einheit,
            [(z.lastzyklus, z.wert) for z in zeilen if z.signal == signal],
        )
        for signal, name in GEZEIGT.items()
    ]
