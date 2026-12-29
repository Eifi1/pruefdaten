"""Die festen Wertemengen, je einmal für Datenbank, Plattform, Schnittstelle und Oberfläche.

Aus einem Typ entstehen die Bedingung in der Datenbank (bedingung) und über die Beschreibung
der Schnittstelle der Typ der Oberfläche. Ein Tippfehler fällt damit schon der Typprüfung auf.
Ein neuer Wert braucht eine Migration, wo die Datenbank ihn prüft.
"""

from typing import Literal, TypeAliasType, get_args

# Wo eine Messdatei steht
type Status = Literal["eingegangen", "geprueft", "quarantaene", "abgebrochen"]
# Wie ein Lauf der Untersuchung endete
type Ergebnis = Literal["geprueft", "quarantaene", "abgebrochen", "ueberholt", "fehler"]
# Wo er anhielt
type Schritt = Literal["laden", "erkennen", "vereinheitlichen", "rechnen", "schreiben"]
# Wie eine Fassung einer Regel steht
type Regelstand = Literal["vorschlag", "freigegeben", "abgeloest", "verworfen"]
# Was mit einer Fassung eines Berichts für einen Kunden geschah
type Weitergabeart = Literal["weitergegeben", "nicht_noetig"]
# Wo eine FE-Rechnung steht
type FeStatus = Literal["wartet", "rechnet", "fertig", "gescheitert", "abgebrochen"]
# Wie fein der Prüfkörper vernetzt ist
type FeNetz = Literal["grob", "mittel", "fein"]


def werte(typ: TypeAliasType) -> tuple[str, ...]:
    """Die Werte eines der Typen hier, in ihrer Reihenfolge."""
    return get_args(typ.__value__)


def bedingung(spalte: str, typ: TypeAliasType) -> str:
    """Die Prüfbedingung der Datenbank: Die Spalte trägt nur diese Werte."""
    return f"{spalte} IN ({', '.join(f"'{w}'" for w in werte(typ))})"
