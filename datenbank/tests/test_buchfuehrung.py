from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pruefdaten_datenbank.modelle import Datei, Fassung, Pruefstand

SCHLUESSEL = "rohdaten/P1/2026/03/04/P1-V001_0002.tdms"


def datei(sitzung: Session, **werte: object) -> Datei:
    stand = Pruefstand(name="P1")
    sitzung.add(stand)
    sitzung.flush()
    neu = Datei(schluessel=SCHLUESSEL, pruefstand_id=stand.id, **werte)
    sitzung.add(neu)
    sitzung.flush()
    return neu


def test_neue_datei_ist_eingegangen_und_nicht_geloescht(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        neu = datei(sitzung)
        sitzung.refresh(neu)

        assert neu.status == "eingegangen"
        assert neu.deleted is False
        assert neu.eingegangen_am is not None
        assert neu.versuch_id is None  # vor der Klassifizierung keinem Versuch zugeordnet


def test_status_nur_aus_der_liste(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung, pytest.raises(IntegrityError, match="ck_datei_status"):
        datei(sitzung, status="erledigt")


def test_loeschvermerk_braucht_einen_zeitpunkt(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung, pytest.raises(IntegrityError, match="loeschvermerk"):
        datei(sitzung, deleted=True)

    with Session(datenbank) as sitzung:
        geloescht = datei(sitzung, deleted=True, deleted_at=datetime(2026, 3, 18, tzinfo=UTC))
        assert geloescht.id is not None


def test_ein_schluessel_steht_nur_einmal_in_der_buchfuehrung(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        erste = datei(sitzung)
        sitzung.add(Datei(schluessel=SCHLUESSEL, pruefstand_id=erste.pruefstand_id))
        with pytest.raises(IntegrityError, match="uq_datei_schluessel"):
            sitzung.flush()


def test_nachlieferung_ist_eine_weitere_fassung_derselben_datei(datenbank: Engine) -> None:
    with Session(datenbank) as sitzung:
        eine = datei(sitzung)
        for nummer, inhalt in [(1, "a" * 64), (2, "b" * 64)]:
            sitzung.add(
                Fassung(
                    datei_id=eine.id,
                    nummer=nummer,
                    speicher_fassung=f"v{nummer}",
                    sha256=inhalt,
                    groesse_byte=1000,
                )
            )
        sitzung.flush()

        sitzung.add(
            Fassung(
                datei_id=eine.id, nummer=2, speicher_fassung="v3", sha256="c" * 64, groesse_byte=1
            )
        )
        with pytest.raises(IntegrityError, match="uq_fassung_datei_id_nummer"):
            sitzung.flush()
