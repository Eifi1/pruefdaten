"""Was unter der Kennung einer Person festgehalten ist."""

import posixpath
from collections.abc import Callable
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import (
    Abgleichslauf,
    Datei,
    Ereignis,
    Pruefbericht,
    Regel,
    Vergleich,
    Versuch,
    VersuchAenderung,
    Weitergabe,
)
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_plattform.pruefbericht.laufvergleich import kennung as kennung_des_vergleichs
from pruefdaten_schnittstelle import modelle as m

HANDLUNGEN = 50


def handlungen(sitzung: Session, kennung: str) -> list[m.Handlung]:
    """Was unter einer Kennung festgehalten ist, über alle Tabellen, das Jüngste zuerst."""
    gefunden: list[m.Handlung] = []

    def lies[*T](
        was: Select[*T],
        von: Any,
        am: Any,
        text: Callable[[Any], str],
        verweis: Callable[[Any], str],
    ) -> None:
        """Eine Tabelle: von ist die Spalte der Kennung, am die Zeit dazu."""
        for zeile in sitzung.execute(
            was.where(von == kennung).order_by(am.desc()).limit(HANDLUNGEN)
        ).all():
            gefunden.append(
                m.Handlung(
                    zeit=zeile.zeit,
                    was=text(zeile),
                    verweis=verweis(zeile),
                    name=zeile.name,
                    rolle=getattr(zeile, "rolle", None),
                )
            )

    a, e, g, r, v, b, w = (
        VersuchAenderung,
        Ereignis,
        Abgleichslauf,
        Regel,
        Vergleich,
        Pruefbericht,
        Weitergabe,
    )
    lies(
        select(
            a.zeit, a.wer.label("name"), a.feld, a.versuch_id, Versuch.name.label("versuch")
        ).join(Versuch, Versuch.id == a.versuch_id),
        a.wer_kennung,
        a.zeit,
        lambda z: f"{z.versuch}: {z.feld} geändert",
        lambda z: f"/versuche/{z.versuch_id}",
    )
    lies(
        select(e.zeit, e.wer.label("name"), e.grund, e.datei_id, Datei.schluessel).join(
            Datei, Datei.id == e.datei_id
        ),
        e.wer_kennung,
        e.zeit,
        lambda z: f"{posixpath.basename(z.schluessel)}: {z.grund}",
        lambda z: f"/dateien/{z.datei_id}",
    )
    lies(
        select(g.zeit, g.wer.label("name")),
        g.wer_kennung,
        g.zeit,
        lambda _: "Abgleich ausgelöst",
        lambda _: "/",
    )
    regel = (r.messprogramm, r.pruefstand, r.fassung)

    def regelname(z: Any) -> str:
        an = f" an {z.pruefstand}" if z.pruefstand else ""
        return f"Regel {z.messprogramm}{an}, Fassung {z.fassung}"

    lies(
        select(r.vorgeschlagen_am.label("zeit"), r.vorgeschlagen_von.label("name"), *regel),
        r.vorgeschlagen_kennung,
        r.vorgeschlagen_am,
        lambda z: f"{regelname(z)} vorgeschlagen",
        lambda _: "/regeln",
    )
    lies(
        select(
            r.freigegeben_am.label("zeit"),
            r.freigegeben_von.label("name"),
            r.freigegeben_rolle.label("rolle"),
            *regel,
        ),
        r.freigegeben_kennung,
        r.freigegeben_am,
        lambda z: f"{regelname(z)} freigegeben",
        lambda _: "/regeln",
    )
    lies(
        select(v.angelegt_am.label("zeit"), v.angelegt_von.label("name"), v.id, v.nummer),
        v.angelegt_kennung,
        v.angelegt_am,
        lambda z: f"{kennung_des_vergleichs(z.nummer)} angelegt",
        lambda z: f"/vergleiche/{z.id}",
    )
    bericht = (
        b.nummer,
        b.versuch_id,
        b.vergleich_id,
        Versuch.name.label("versuch"),
        v.nummer.label("vb"),
    )

    def berichtsname(z: Any) -> str:
        wozu = z.versuch or kennung_des_vergleichs(z.vb)
        return f"{wozu}: Bericht, Fassung {z.nummer}"

    def zum_bericht(z: Any) -> str:
        return f"/versuche/{z.versuch_id}" if z.versuch_id else f"/vergleiche/{z.vergleich_id}"

    def berichte(*spalten: Any) -> Select[Any]:
        return (
            select(*spalten, *bericht)
            .select_from(b)
            .outerjoin(Versuch, Versuch.id == b.versuch_id)
            .outerjoin(v, v.id == b.vergleich_id)
        )

    lies(
        berichte(b.erstellt_am.label("zeit"), b.erstellt_von.label("name")),
        b.erstellt_kennung,
        b.erstellt_am,
        lambda z: f"{berichtsname(z)} erstellt",
        zum_bericht,
    )
    lies(
        berichte(
            b.freigegeben_am.label("zeit"),
            b.freigegeben_von.label("name"),
            b.freigegeben_rolle.label("rolle"),
        ),
        b.freigegeben_kennung,
        b.freigegeben_am,
        lambda z: f"{berichtsname(z)} freigegeben",
        zum_bericht,
    )
    lies(
        berichte(w.erfasst_am.label("zeit"), w.erfasst_von.label("name"), w.empfaenger).join(
            w, w.pruefbericht_id == b.id
        ),
        w.erfasst_kennung,
        w.erfasst_am,
        lambda z: f"{berichtsname(z)}: Weitergabe an {z.empfaenger} eingetragen",
        zum_bericht,
    )
    lies(
        select(
            Vorschrift.freigegeben_am.label("zeit"),
            Vorschrift.freigegeben_von.label("name"),
            Vorschrift.freigegeben_rolle.label("rolle"),
            Vorschrift.version,
        ),
        Vorschrift.freigegeben_kennung,
        Vorschrift.freigegeben_am,
        lambda z: f"Rechenvorschrift {z.version} freigegeben",
        lambda _: "/rechenvorschriften",
    )
    return sorted(gefunden, key=lambda h: h.zeit, reverse=True)[:HANDLUNGEN]
