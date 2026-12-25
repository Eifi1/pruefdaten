"""Wo jemand hinsehen muss, und wer."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Datei,
    Pruefbericht,
    Vergleich,
    Versuch,
    Weitergabe,
)
from pruefdaten_plattform.pruefbericht.ablage import (
    Reihe,
    laeufe_des_vergleichs,
    lage_des_vergleichs,
)
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_plattform.pruefbericht.weitergabe import ausstehende
from pruefdaten_schnittstelle import modelle as m
from pruefdaten_schnittstelle.abfragen.pruefberichte import fassungen_der_reihe, pruefbericht

OHNE_KONTAKT_S = 3600  # so lange darf ein Messrechner schweigen
ABGLEICH_FAELLIG_S = 3600


def meldungen_zum_stand(
    s: m.Stand,
    quarantaene: list[Datei],
    erste_datei: datetime | None,
) -> list[m.Meldung]:
    """Wo jemand hinsehen muss, und wer. Fachliches geht an pruefen, Technisches an verwaltung."""
    meldungen = [
        m.Meldung(
            art="quarantaene",
            zustaendig="pruefen",
            text=f"{d.schluessel.rsplit('/', 1)[-1]}: {d.quarantaene_grund}",
            verweis=f"/dateien/{d.id}",
            seit=d.eingegangen_am,
        )
        for d in quarantaene
    ]
    meldungen += [
        m.Meldung(
            art="liegen_geblieben",
            zustaendig="pruefen",
            text=f"{g.pruefstand}: {g.datei} ist liegen geblieben, übergeben oder verwerfen?",
            verweis="/",
            seit=g.gemeldet_am,
        )
        for g in s.liegen_geblieben
        if g.entscheid is None
    ]
    meldungen += [
        m.Meldung(
            art="fehlgeschlagen",
            zustaendig="verwaltung",
            text=f"{f.schluessel.rsplit('/', 1)[-1]}: {f.fehler}",
            verweis=f"/dateien/{f.datei_id}",
            seit=f.fehler_am,
        )
        for f in s.fehlgeschlagen
    ]
    for rechner in s.messrechner:
        alter = (
            (s.zeit - rechner.letzter_kontakt).total_seconds() if rechner.letzter_kontakt else None
        )
        if alter is None or alter > OHNE_KONTAKT_S:
            meldungen.append(
                m.Meldung(
                    art="messrechner",
                    zustaendig="verwaltung",
                    text=f"Der Messrechner von {rechner.pruefstand} meldet sich nicht",
                    verweis="/",
                    seit=rechner.letzter_kontakt,
                )
            )
        elif rechner.wartet_auf_hochladen:
            aelteste = rechner.wartend[0] if rechner.wartend else None
            meldungen.append(
                m.Meldung(
                    art="nicht_hochgeladen",
                    zustaendig="verwaltung",
                    text=f"{rechner.pruefstand}: {rechner.wartet_auf_hochladen} fertige Dateien "
                    "gehen nicht hoch" + (f", zuletzt «{aelteste.fehler}»" if aelteste else ""),
                    verweis="/",
                    seit=aelteste.fertig_seit if aelteste else None,
                )
            )
    for lauf in s.profillaeufe:
        if lauf.zustand == "stockt":
            meldungen.append(
                m.Meldung(
                    art="profil_stockt",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch} auf {lauf.pruefstand} stockt, Lastzyklus "
                    f"{lauf.letzter_lastzyklus} von {lauf.lastzyklen_geplant or '?'}",
                    verweis=f"/versuche/{lauf.versuch_id}",
                    seit=lauf.seit,
                )
            )
        if lauf.laufend and lauf.laufend.verletzt:
            meldungen.append(
                m.Meldung(
                    art="regelguete_laufend",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch}, {lauf.laufend.datei} läuft noch: "
                    f"{lauf.laufend.verletzt}",
                    verweis=f"/versuche/{lauf.versuch_id}",
                    seit=lauf.laufend.geaendert,
                )
            )
        juengste = lauf.juengste_ueberschreitungen[:1]
        if juengste and juengste[0].lastzyklus == lauf.letzter_lastzyklus:
            meldungen.append(
                m.Meldung(
                    art="regelguete",
                    zustaendig="pruefen",
                    text=f"{lauf.versuch}, Lastzyklus {juengste[0].lastzyklus}: {juengste[0].text}",
                    verweis=f"/dateien/{juengste[0].datei_id}",
                    seit=lauf.letzter_start,
                )
            )
    if s.mit_loeschvermerk:
        meldungen.append(
            m.Meldung(
                art="fehlt_im_speicher",
                zustaendig="verwaltung",
                text=f"{s.mit_loeschvermerk} verbuchte Dateien fehlen im Speicher",
                verweis="/dateien?status=geloescht",
                seit=None,
            )
        )
    abgleich = s.letzter_abgleich
    # Fällig ist der Abgleich eine Stunde nach dem letzten Lauf. Ohne jeden Lauf zählt die
    # erste Datei: Eine frisch aufgesetzte Umgebung meldet nicht gleich einen Ausfall.
    zuletzt = abgleich.zeit if abgleich else erste_datei
    if zuletzt is not None and (s.zeit - zuletzt).total_seconds() > ABGLEICH_FAELLIG_S:
        meldungen.append(
            m.Meldung(
                art="abgleich",
                zustaendig="verwaltung",
                text="Der Abgleich ist seit über einer Stunde nicht gelaufen. Läuft die Steuerung?",
                verweis="/",
                seit=abgleich.zeit if abgleich else None,
            )
        )
    if not s.version_freigegeben and s.dateien.get("geprueft", 0) > 0:
        meldungen.append(
            m.Meldung(
                art="freigabe",
                zustaendig="fachverantwortung",
                text=f"Rechenvorschrift {s.installierte_version} ist nicht freigegeben",
                verweis="/rechenvorschriften",
                seit=None,
            )
        )
    return meldungen


def _offene_entwuerfe(sitzung: Session) -> list[tuple[Pruefbericht, str]]:
    """Jüngste Fassungen zu Dauerläufen, die noch niemand freigegeben hat."""
    juengste = (
        select(func.max(Pruefbericht.nummer))
        .where(Pruefbericht.versuch_id == Versuch.id)
        .correlate(Versuch)
        .scalar_subquery()
    )
    return [
        (z[0], z[1])
        for z in sitzung.execute(
            select(Pruefbericht, Versuch.name)
            .join(Versuch, Versuch.id == Pruefbericht.versuch_id)
            .where(Pruefbericht.freigegeben_am.is_(None), Pruefbericht.nummer == juengste)
            .order_by(Pruefbericht.erstellt_am.desc())
            .limit(50)
        )
    ]


def meldungen_zu_berichten(sitzung: Session) -> list[m.Meldung]:
    """Was freizugeben ist, und welchem Kunden eine neue Fassung fehlt."""
    meldungen = [
        m.Meldung(
            art="pruefbericht",
            zustaendig="fachverantwortung",
            text=f"{versuch}: Prüfbericht, Fassung {b.nummer} wartet auf die Freigabe",
            verweis=f"/versuche/{b.versuch_id}",
            seit=b.erstellt_am,
        )
        for b, versuch in _offene_entwuerfe(sitzung)
    ]
    for v in sitzung.scalars(select(Vergleich).order_by(Vergleich.nummer.desc())):
        lage = lage_des_vergleichs(sitzung, laeufe_des_vergleichs(sitzung, v.id))
        fassungen = fassungen_der_reihe(sitzung, Reihe("vergleich", v.id))
        juengste, name = fassungen[0], kennung_des_vergleichs(v.nummer)
        if juengste.freigegeben_am is None and juengste.grundlage == lage.grundlage:
            meldungen.append(
                m.Meldung(
                    art="vergleichsbericht",
                    zustaendig="fachverantwortung",
                    text=f"{name}: Vergleichsbericht, Fassung {juengste.nummer} wartet auf die "
                    "Freigabe",
                    verweis=f"/vergleiche/{v.id}",
                    seit=juengste.erstellt_am,
                )
            )
        # Eine neue Fassung entsteht hier nie von selbst. Gemeldet wird das erst, wenn sie
        # sich erstellen lässt und jemand auf sie wartet
        elif juengste.grundlage != lage.grundlage and lage.fertig and lage.hindernis is None:
            wartet = sitzung.scalar(
                select(func.count())
                .select_from(Weitergabe)
                .where(Weitergabe.pruefbericht_id.in_([b.id for b in fassungen]))
            )
            if wartet:
                meldungen.append(
                    m.Meldung(
                        art="vergleich_ueberholt",
                        zustaendig="pruefen",
                        text=f"{name} ging an Kunden und ist überholt, eine neue Fassung fehlt",
                        verweis=f"/vergleiche/{v.id}",
                        seit=None,
                    )
                )
    for a in ausstehende(sitzung):
        _, name = pruefbericht(sitzung, a.gilt.id) or (None, "")
        hat = f"hat Fassung {a.hat}" if a.hat else "hat keine Fassung"
        meldungen.append(
            m.Meldung(
                art="weitergabe",
                zustaendig="pruefen",
                text=f"{name.partition('-')[2]}: {a.empfaenger} {hat}, gültig ist "
                f"Fassung {a.gilt.nummer}",
                verweis=f"/versuche/{a.gilt.versuch_id}"
                if a.gilt.versuch_id
                else f"/vergleiche/{a.gilt.vergleich_id}",
                seit=a.gilt.freigegeben_am,
            )
        )
    return meldungen
