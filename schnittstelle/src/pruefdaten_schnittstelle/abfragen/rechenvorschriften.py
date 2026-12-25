"""Versionen der Rechenvorschrift und ihr Quelltext."""

import re
from dataclasses import asdict
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, DimMessdatei, FaktKennwertDatei
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.herkunft import fingerabdruck, stellen
from pruefdaten_fachlogik.herkunft import quelltext as herkunft_quelltext
from pruefdaten_plattform.nachrechnen import (
    auswirkungen,
    freigegebene,
    nachzurechnen,
    unterschiede_zu,
)
from pruefdaten_schnittstelle import modelle_rechnung as m


def nicht_nachgerechnet(sitzung: Session) -> int:
    return len(nachzurechnen(sitzung))


def _reihenfolge(version: str) -> list[int]:
    return [int(teil) for teil in re.findall(r"\d+", version)]


def _aenderungen(sitzung: Session, alt: str | None, neu: str) -> list[m.GeaenderteRechnung] | None:
    anders = unterschiede_zu(sitzung, alt, neu) if alt else None
    if anders is None:
        return None
    return [m.GeaenderteRechnung(bezeichnung=u.bezeichnung, art=u.art) for u in anders]


def folgen(sitzung: Session) -> list[m.Auswirkung]:
    return [
        m.Auswirkung(
            name=a.rechnung.name,
            bezeichnung=a.rechnung.bezeichnung,
            braucht=list(a.rechnung.braucht),
            dateien=len(a.dateien),
            beispiel=a.dateien[-1] if a.dateien else None,
            versuche=[m.BetroffenerVersuch(id=i, name=n) for i, n in sorted(a.versuche.items())],
        )
        for a in auswirkungen(sitzung)
    ]


def rechenvorschriften(sitzung: Session) -> m.Rechenvorschriften:
    je_version = {
        zeile[0]: zeile[1]
        for zeile in sitzung.execute(
            select(FaktKennwertDatei.version, func.count())
            .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
            .where(FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung)
            .group_by(FaktKennwertDatei.version)
        )
    }
    bekannt = {v.version: v for v in sitzung.scalars(select(Vorschrift))}
    nummern = sorted(bekannt.keys() | {VERSION}, key=_reihenfolge, reverse=True)
    versionen = [
        m.Rechenvorschrift(
            version=version,
            installiert=version == VERSION,
            freigegeben_am=v.freigegeben_am if v else None,
            freigegeben_von=v.freigegeben_von if v else None,
            bemerkung=v.bemerkung if v else None,
            dateien=je_version.get(version, 0),
            quelltext=version == VERSION or bool(v and v.quelltext),
            vorige=vorige,
            aenderungen=_aenderungen(sitzung, vorige, version),
        )
        for version, vorige in zip(nummern, [*nummern[1:], None], strict=True)
        for v in [bekannt.get(version)]
    ]
    return m.Rechenvorschriften(
        installiert=VERSION,
        geprueft=sitzung.scalars(
            select(func.count())
            .select_from(Datei)
            .where(Datei.status == "geprueft", ~Datei.deleted)
        ).one(),
        betroffen=len(nachzurechnen(sitzung, auch_gerechnete=True)),
        nicht_nachgerechnet=nicht_nachgerechnet(sitzung),
        aenderungen=_aenderungen(sitzung, freigegebene(sitzung), VERSION),
        versionen=versionen,
    )


def quelltext(sitzung: Session, version: str) -> m.Quelltext | None:
    """Der abgelegte Quelltext einer Version, für die installierte notfalls der installierte."""
    v = sitzung.get(Vorschrift, version)
    herkunft: Literal["abgelegt", "installiert"]
    if v is not None and v.quelltext is not None:
        dateien, gefunden, am, herkunft = v.quelltext, v.stellen or [], v.quelltext_am, "abgelegt"
    elif version == VERSION:
        dateien = herkunft_quelltext()
        gefunden, am, herkunft = [asdict(s) for s in stellen(dateien)], None, "installiert"
    else:
        return None
    installiert = herkunft_quelltext() if version == VERSION else None
    return m.Quelltext(
        version=version,
        herkunft=herkunft,
        abgelegt_am=am,
        weicht_ab=installiert is not None and fingerabdruck(installiert) != fingerabdruck(dateien),
        dateien=[m.Quelldatei(name=name, inhalt=inhalt) for name, inhalt in dateien.items()],
        stellen=[m.Stelle.model_validate(s) for s in gefunden],
    )
