"""Was ein Prüfbericht zeigt, aus Buchführung und Kennwerten gesammelt.

Gelesen werden die Sichten des Labors: je Lastzyklus die gültige Fassung in der zuletzt
freigegebenen Rechenvorschrift. Das Ergebnis lässt sich als JSON ablegen, und aus dem
JSON allein entsteht das PDF.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Grenze, Pruefstand, Rechenvorschrift, Versuch
from pruefdaten_fachlogik.verzeichnis import (
    KLASSIERUNG_NACH_MESSGROESSE,
    NACH_SIGNAL,
    REGELKREISE,
)
from pruefdaten_plattform.grenzen import verletzt
from pruefdaten_plattform.verbuchen import Sitzungen

# So viele Punkte zeichnet ein Diagramm höchstens. Darüber bleiben je Abschnitt der kleinste
# und der grösste Wert, Ausreisser gehen also nicht verloren.
PUNKTE_HOECHSTENS = 1000


class NichtsZuBerichten(Exception):
    """Zu diesem Versuch gibt es noch keine freigegebenen Kennwerte."""


# --- Grundlage: worauf ein Bericht beruht ------------------------------------------------


@dataclass(frozen=True)
class Gerechnet:
    datei_id: int
    lastzyklus: int | None
    fassung: int
    version: str


@dataclass(frozen=True)
class Grenzpaar:
    r2_mindestens: float
    abweichung_hoechstens: float
    eigen: bool = False


@dataclass(frozen=True)
class Grundlage:
    """Alles, wovon der Inhalt eines Berichts abhängt, ohne die Kennwerte selbst: Die sind
    durch Datei, Fassung und Version bestimmt."""

    stammdaten: dict[str, str | int | None]
    gerechnet: tuple[Gerechnet, ...]
    ohne_kennwerte: tuple[tuple[int, str], ...]  # Dateien und ihr Status
    grenzen: dict[str, Grenzpaar]

    @property
    def geplant(self) -> int | None:
        wert = self.stammdaten["lastzyklen_geplant"]
        return wert if isinstance(wert, int) else None

    @property
    def nummern(self) -> set[int]:
        return {g.lastzyklus for g in self.gerechnet if g.lastzyklus is not None}

    @property
    def fehlend(self) -> list[int]:
        """Lastzyklen ohne Kennwerte, bis zum geplanten Ende oder bis zum letzten bekannten."""
        nummern = self.nummern
        ende = max(self.geplant or 0, max(nummern, default=0))
        return [n for n in range(1, ende + 1) if n not in nummern]

    @property
    def fertig(self) -> bool:
        """Alle geplanten Lastzyklen sind ausgewertet, mit einer Version, und nichts wartet.

        Während die Steuerung nach einer Freigabe nachrechnet, tragen die Dateien zwei
        Versionen. Ein Bericht je nachgerechneter Datei wäre sinnlos.
        """
        return (
            self.geplant is not None
            and not self.fehlend
            and len({g.version for g in self.gerechnet}) == 1
            and all(status != "eingegangen" for _, status in self.ohne_kennwerte)
        )

    @property
    def pruefsumme(self) -> str:
        inhalt = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(inhalt.encode()).hexdigest()


def grundlagen(sitzung: Session, versuch_id: int | None = None) -> dict[int, Grundlage]:
    """Je Versuch die Grundlage, auf der sein Bericht heute beruhte."""
    versuche = select(Versuch, Pruefstand).join(Pruefstand, Pruefstand.id == Versuch.pruefstand_id)
    dateien = (
        select(Datei.versuch_id, Datei.id, Datei.status)
        .where(Datei.versuch_id.is_not(None))
        .order_by(Datei.id)
    )
    eigene = select(Grenze)
    sicht = (
        "SELECT versuch_id, datei_id, lastzyklus, fassung, version FROM kennwerte.sicht_messdatei"
    )
    if versuch_id is not None:
        versuche = versuche.where(Versuch.id == versuch_id)
        dateien = dateien.where(Datei.versuch_id == versuch_id)
        eigene = eigene.where(Grenze.versuch_id == versuch_id)
        sicht += " WHERE versuch_id = :versuch"

    gerechnet: dict[int, list[Gerechnet]] = defaultdict(list)
    for z in sitzung.execute(text(sicht), {"versuch": versuch_id} if versuch_id else {}):
        gerechnet[z.versuch_id].append(Gerechnet(z.datei_id, z.lastzyklus, z.fassung, z.version))
    mit_kennwerten = {g.datei_id for liste in gerechnet.values() for g in liste}
    ohne: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for versuch, datei_id, status in sitzung.execute(dateien):
        if versuch is not None and (datei_id not in mit_kennwerten or status != "geprueft"):
            ohne[versuch].append((datei_id, status))
    grenzen: dict[int, dict[str, Grenzpaar]] = defaultdict(dict)
    for g in sitzung.scalars(eigene):
        grenzen[g.versuch_id][g.regelkreis] = Grenzpaar(
            g.r2_mindestens, g.abweichung_hoechstens, eigen=True
        )
    ueblich = {r.name: Grenzpaar(r.r2_mindestens, r.abweichung_hoechstens) for r in REGELKREISE}
    return {
        v.id: Grundlage(
            stammdaten={
                "versuch": v.name,
                "pruefstand": stand.name,
                "messprogramm": stand.messprogramm,
                "auftrag": v.auftrag,
                "projekt": v.projekt,
                "pruefling": v.pruefling,
                "lastzyklen_geplant": v.lastzyklen_geplant,
            },
            gerechnet=tuple(sorted(gerechnet[v.id], key=lambda g: g.datei_id)),
            ohne_kennwerte=tuple(ohne[v.id]),
            grenzen=ueblich | grenzen[v.id],
        )
        for v, stand in sitzung.execute(versuche)
    }


# --- Daten: was im Bericht steht ---------------------------------------------------------

type Punkt = tuple[int, float]  # Lastzyklus und Wert


@dataclass(frozen=True)
class RegelguetePunkt:
    lastzyklus: int
    r2: float | None
    abweichung_anteil: float | None
    rmse: float
    r2_verletzt: bool
    abweichung_verletzt: bool


@dataclass(frozen=True)
class Regelguete:
    regelkreis: str
    name: str
    einheit: str
    grenze: Grenzpaar
    lastzyklen: int
    r2_kleinstes: Punkt | None
    abweichung_groesste: Punkt | None
    rmse_mittel: float
    ausserhalb: list[RegelguetePunkt]  # alle Lastzyklen, die eine Grenze verletzen
    r2: list[Punkt]
    abweichung: list[Punkt]


@dataclass(frozen=True)
class Verlauf:
    name: str
    einheit: str
    erster: Punkt
    letzter: Punkt
    kleinster: Punkt
    groesster: Punkt
    aenderung_anteil: float | None  # letzter gegen ersten; leer, wo ein Verhältnis nichts sagt
    punkte: list[Punkt]


@dataclass(frozen=True)
class Stufe:
    schwingbreite: float
    mittelwert: float
    anzahl: int


@dataclass(frozen=True)
class Kollektiv:
    name: str
    einheit: str
    klassenbreite: float | None
    messdateien: int
    summe: int
    stufen: list[Stufe]  # die grösste Schwingbreite zuerst
    summenlinie: list[tuple[int, float]]  # Summenhäufigkeit und Schwingbreite


@dataclass(frozen=True)
class OhneKennwerte:
    datei: str
    lastzyklus: int | None
    status: str
    grund: str | None


@dataclass(frozen=True)
class Vorschrift:
    version: str
    freigegeben_am: datetime | None
    freigegeben_von: str | None
    messdateien: int


@dataclass(frozen=True)
class Berichtsdaten:
    stammdaten: dict[str, str | int | None]
    grundlage: str
    ausgewertet: int  # verschiedene Lastzyklen
    fehlend: str  # als Bereiche, «4, 7–9»; leer, wenn keiner fehlt
    schwingspiele: int | None
    erster_start: datetime | None
    letzter_start: datetime | None
    regelguete: list[Regelguete]
    verlaeufe: list[Verlauf]
    kollektive: list[Kollektiv]
    ohne_kennwerte: list[OhneKennwerte]
    nachgeliefert: list[tuple[int, int]]  # Lastzyklus und gültige Fassung
    vorschriften: list[Vorschrift]

    def als_json(self) -> dict[str, Any]:
        inhalt: dict[str, Any] = json.loads(
            json.dumps(asdict(self), default=lambda wert: wert.isoformat())
        )
        return inhalt


def bereiche(nummern: Sequence[int]) -> str:
    """Aufsteigende Nummern kurz geschrieben: 4, 7, 8, 9 wird zu «4, 7–9»."""
    teile: list[tuple[int, int]] = []
    for n in nummern:
        if teile and n == teile[-1][1] + 1:
            teile[-1] = (teile[-1][0], n)
        else:
            teile.append((n, n))
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in teile)


def verduenne(punkte: Sequence[Punkt], hoechstens: int = PUNKTE_HOECHSTENS) -> list[Punkt]:
    """Höchstens so viele Punkte, je Abschnitt der kleinste und der grösste Wert."""
    if len(punkte) <= hoechstens:
        return list(punkte)
    je_abschnitt = -(-len(punkte) // (hoechstens // 2))
    behalten: list[Punkt] = []
    for anfang in range(0, len(punkte), je_abschnitt):
        abschnitt = punkte[anfang : anfang + je_abschnitt]
        kleinster = min(abschnitt, key=lambda p: p[1])
        groesster = max(abschnitt, key=lambda p: p[1])
        behalten += sorted({kleinster, groesster})
    return behalten


def _verlauf(name: str, einheit: str, punkte: list[Punkt], *, verhaeltnis: bool) -> Verlauf | None:
    if not punkte:
        return None
    erster, letzter = punkte[0], punkte[-1]
    return Verlauf(
        name=name,
        einheit=einheit,
        erster=erster,
        letzter=letzter,
        kleinster=min(punkte, key=lambda p: p[1]),
        groesster=max(punkte, key=lambda p: p[1]),
        aenderung_anteil=letzter[1] / erster[1] - 1
        if verhaeltnis and erster[1] and len(punkte) > 1
        else None,
        punkte=punkte,
    )


def summenlinie(stufen: Iterable[Stufe]) -> list[tuple[int, float]]:
    """Wie oft jede Schwingbreite erreicht oder überschritten wurde, als Treppe."""
    je_breite: dict[float, int] = defaultdict(int)
    for s in stufen:
        je_breite[s.schwingbreite] += s.anzahl
    linie: list[tuple[int, float]] = []
    summe = 0
    for breite in sorted(je_breite, reverse=True):
        linie.append((max(summe, 1), breite))
        summe += je_breite[breite]
        linie.append((summe, breite))
    return linie


def _regelguete(
    sitzung: Session, versuch_id: int, grenzen: Mapping[str, Grenzpaar]
) -> list[Regelguete]:
    ergebnis = []
    for kreis in REGELKREISE:
        zeilen = sitzung.execute(
            text(
                "SELECT g.lastzyklus, g.r2, g.rmse, g.groesste_abweichung, g.einheit, "
                "(o.wert - u.wert) / 2 AS amplitude "
                "FROM kennwerte.sicht_regelguete g "
                "LEFT JOIN kennwerte.sicht_kennwerte o ON o.versuch_id = :versuch "
                "  AND o.datei_id = g.datei_id AND o.signal = :soll AND o.kennwert = 'maximum' "
                "LEFT JOIN kennwerte.sicht_kennwerte u ON u.versuch_id = :versuch "
                "  AND u.datei_id = g.datei_id AND u.signal = :soll AND u.kennwert = 'minimum' "
                "WHERE g.versuch_id = :versuch AND g.regelkreis = :kreis "
                "AND g.lastzyklus IS NOT NULL ORDER BY g.lastzyklus, g.datei_id"
            ),
            {"versuch": versuch_id, "soll": kreis.soll_signal, "kreis": kreis.name},
        ).all()
        if not zeilen:
            continue
        grenze = grenzen[kreis.name]
        punkte = []
        for z in zeilen:
            anteil = z.groesste_abweichung / z.amplitude if z.amplitude else None
            r2_verletzt, abweichung_verletzt = verletzt(z.r2, anteil, grenze)
            punkte.append(
                RegelguetePunkt(
                    z.lastzyklus, z.r2, anteil, z.rmse, r2_verletzt, abweichung_verletzt
                )
            )
        r2 = [(p.lastzyklus, p.r2) for p in punkte if p.r2 is not None]
        abweichung = [
            (p.lastzyklus, p.abweichung_anteil) for p in punkte if p.abweichung_anteil is not None
        ]
        ergebnis.append(
            Regelguete(
                regelkreis=kreis.name,
                name=NACH_SIGNAL[kreis.ist_signal].messgroesse,
                einheit=zeilen[0].einheit,
                grenze=grenze,
                lastzyklen=len(punkte),
                r2_kleinstes=min(r2, key=lambda p: p[1], default=None),
                abweichung_groesste=max(abweichung, key=lambda p: p[1], default=None),
                rmse_mittel=sum(p.rmse for p in punkte) / len(punkte),
                ausserhalb=[p for p in punkte if p.r2_verletzt or p.abweichung_verletzt],
                r2=r2,
                abweichung=abweichung,
            )
        )
    return ergebnis


def _kollektive(sitzung: Session, versuch_id: int) -> list[Kollektiv]:
    """Je gemessenem Ist-Signal das Kollektiv des Dauerlaufs, beide Richtungen zusammen.

    Zusammengezählt wird nur innerhalb einer Fassung der Klassengrenzen, hier der neuesten.
    """
    zeilen = sitzung.execute(
        text(
            "SELECT signal, einheit, schwingbreite, mittelwert, "
            "sum(anzahl_schwingspiele)::bigint AS anzahl "
            "FROM kennwerte.sicht_kollektiv k WHERE versuch_id = :versuch AND grenzen_fassung = ("
            "  SELECT max(grenzen_fassung) FROM kennwerte.sicht_kollektiv "
            "  WHERE versuch_id = :versuch AND signal = k.signal) "
            "GROUP BY signal, einheit, schwingbreite, mittelwert "
            "ORDER BY signal, schwingbreite DESC, mittelwert"
        ),
        {"versuch": versuch_id},
    ).all()
    dateien = {
        z.signal: z.anzahl
        for z in sitzung.execute(
            text(
                "SELECT signal, count(DISTINCT datei_id) AS anzahl "
                "FROM kennwerte.sicht_kollektiv WHERE versuch_id = :versuch GROUP BY signal"
            ),
            {"versuch": versuch_id},
        )
    }
    je_signal: dict[tuple[str, str], list[Stufe]] = defaultdict(list)
    for z in zeilen:
        kanal = NACH_SIGNAL.get(z.signal)
        if kanal is not None and kanal.rolle != "soll":
            je_signal[z.signal, z.einheit].append(Stufe(z.schwingbreite, z.mittelwert, z.anzahl))
    ergebnis = []
    for (signal, einheit), stufen in je_signal.items():
        klassierung = KLASSIERUNG_NACH_MESSGROESSE.get(NACH_SIGNAL[signal].messgroesse)
        ergebnis.append(
            Kollektiv(
                name=NACH_SIGNAL[signal].bezeichnung,
                einheit=einheit,
                klassenbreite=klassierung.klassenbreite if klassierung else None,
                messdateien=dateien[signal],
                summe=sum(s.anzahl for s in stufen),
                stufen=stufen,
                summenlinie=summenlinie(stufen),
            )
        )
    return ergebnis


def sammle(sitzungen: Sitzungen, versuch_id: int) -> Berichtsdaten:
    """Sammelt alles für den Bericht, aus einem einzigen Stand der Datenbank.

    LookupError, wenn es den Versuch nicht gibt; NichtsZuBerichten ohne Kennwerte.
    """
    with sitzungen() as sitzung:
        # Alle Abfragen sehen denselben Stand, auch wenn währenddessen verarbeitet wird
        sitzung.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        grundlage = grundlagen(sitzung, versuch_id).get(versuch_id)
        if grundlage is None:
            raise LookupError(f"Den Versuch {versuch_id} gibt es nicht")
        if not grundlage.nummern:
            raise NichtsZuBerichten("Zu diesem Versuch gibt es noch keine freigegebenen Kennwerte")
        messdateien = sitzung.execute(
            text(
                "SELECT * FROM kennwerte.sicht_messdatei WHERE versuch_id = :versuch "
                "AND lastzyklus IS NOT NULL ORDER BY lastzyklus, datei_id"
            ),
            {"versuch": versuch_id},
        ).all()
        temperatur = sitzung.execute(
            text(
                "SELECT lastzyklus, wert FROM kennwerte.sicht_kennwerte "
                "WHERE versuch_id = :versuch AND signal = 'temperatur' "
                "AND kennwert = 'mittelwert' AND lastzyklus IS NOT NULL "
                "ORDER BY lastzyklus, datei_id"
            ),
            {"versuch": versuch_id},
        ).all()

        def je_datei(spalte: str) -> list[Punkt]:
            return [
                (z.lastzyklus, getattr(z, spalte))
                for z in messdateien
                if getattr(z, spalte) is not None
            ]

        # Ein Verhältnis zum ersten Lastzyklus sagt nur bei der Steifigkeit etwas: Die Arbeit
        # kann um null schwanken, und Grad Celsius haben keinen echten Nullpunkt
        verlaeufe = [
            _verlauf("Steifigkeit", "N/mm", je_datei("steifigkeit_n_je_mm"), verhaeltnis=True),
            _verlauf("Arbeit je Lastzyklus", "J", je_datei("arbeit_j"), verhaeltnis=False),
            _verlauf(
                "Mittlere Temperatur",
                NACH_SIGNAL["temperatur"].einheit,
                [(z.lastzyklus, z.wert) for z in temperatur],
                verhaeltnis=False,
            ),
        ]
        ohne = [
            OhneKennwerte(
                datei=d.schluessel.rsplit("/", 1)[-1],
                lastzyklus=d.lastzyklus,
                status=d.status,
                grund=d.quarantaene_grund or d.fehler,
            )
            for d in sitzung.scalars(
                select(Datei)
                .where(Datei.id.in_([datei_id for datei_id, _ in grundlage.ohne_kennwerte]))
                .order_by(Datei.lastzyklus, Datei.id)
            )
        ]
        je_version: dict[str, int] = defaultdict(int)
        for g in grundlage.gerechnet:
            je_version[g.version] += 1
        starts = [z.startzeit for z in messdateien if z.startzeit is not None]
        schwingspiele = [
            z.anzahl_schwingspiele for z in messdateien if z.anzahl_schwingspiele is not None
        ]
        return Berichtsdaten(
            stammdaten=grundlage.stammdaten,
            grundlage=grundlage.pruefsumme,
            ausgewertet=len(grundlage.nummern),
            fehlend=bereiche(grundlage.fehlend),
            schwingspiele=sum(schwingspiele) if schwingspiele else None,
            erster_start=min(starts, default=None),
            letzter_start=max(starts, default=None),
            regelguete=_regelguete(sitzung, versuch_id, grundlage.grenzen),
            verlaeufe=[v for v in verlaeufe if v is not None],
            kollektive=_kollektive(sitzung, versuch_id),
            ohne_kennwerte=ohne,
            nachgeliefert=[(z.lastzyklus, z.fassung) for z in messdateien if z.fassung > 1],
            vorschriften=[
                Vorschrift(v.version, v.freigegeben_am, v.freigegeben_von, je_version[v.version])
                for v in sitzung.scalars(
                    select(Rechenvorschrift)
                    .where(Rechenvorschrift.version.in_(je_version))
                    .order_by(Rechenvorschrift.freigegeben_am)
                )
            ],
        )
