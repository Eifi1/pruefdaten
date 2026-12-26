"""Teile von Abfragen, die mehrere Themen brauchen."""

from sqlalchemy import func, select

from pruefdaten_datenbank.modelle import Datei, Fassung

anzahl_fassungen = (
    select(func.count(Fassung.id))
    .where(Fassung.datei_id == Datei.id)
    .correlate(Datei)
    .scalar_subquery()
)


# Die Nummer der gültigen Fassung einer Datei, für Abfragen über Fassungen
hoechste_fassung = (
    select(func.max(Fassung.nummer))
    .where(Fassung.datei_id == Datei.id)
    .correlate(Datei)
    .scalar_subquery()
)
