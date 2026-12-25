"""Versionen der Rechenvorschrift und ihr Quelltext."""

from dataclasses import asdict
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, DimMessdatei, FaktKennwertDatei
from pruefdaten_datenbank.modelle import Rechenvorschrift as Vorschrift
from pruefdaten_fachlogik import VERSION
from pruefdaten_fachlogik.herkunft import fingerabdruck, stellen
from pruefdaten_fachlogik.herkunft import quelltext as herkunft_quelltext
from pruefdaten_schnittstelle import modelle as m


def nicht_nachgerechnet(sitzung: Session) -> int:
    gerechnet = (
        select(FaktKennwertDatei.messdatei_key)
        .join(DimMessdatei, DimMessdatei.messdatei_key == FaktKennwertDatei.messdatei_key)
        .where(
            DimMessdatei.buch_id == Datei.id,
            FaktKennwertDatei.fassung == DimMessdatei.gueltige_fassung,
            FaktKennwertDatei.version == VERSION,
        )
        .exists()
    )
    return sitzung.scalars(
        select(func.count())
        .select_from(Datei)
        .where(Datei.status == "geprueft", ~Datei.deleted, ~gerechnet)
    ).one()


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
    versionen = [
        m.Rechenvorschrift(
            version=version,
            installiert=version == VERSION,
            freigegeben_am=v.freigegeben_am if v else None,
            freigegeben_von=v.freigegeben_von if v else None,
            bemerkung=v.bemerkung if v else None,
            dateien=je_version.get(version, 0),
            quelltext=version == VERSION or bool(v and v.quelltext),
        )
        for version in sorted(bekannt.keys() | {VERSION}, reverse=True)
        for v in [bekannt.get(version)]
    ]
    return m.Rechenvorschriften(
        installiert=VERSION,
        geprueft=sitzung.scalars(
            select(func.count())
            .select_from(Datei)
            .where(Datei.status == "geprueft", ~Datei.deleted)
        ).one(),
        nicht_nachgerechnet=nicht_nachgerechnet(sitzung),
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
