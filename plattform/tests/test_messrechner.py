"""Was die Übergabedienste hinterlassen, ohne Speicher. Ein kaputtes Objekt verdeckt nichts."""

import json
from datetime import UTC, datetime
from typing import Any

from pruefdaten_plattform.betrieb.messrechner import lies_lebenszeichen, lies_liegen_gebliebene

ZEIT = "2026-12-19T10:00:00+00:00"
SPAETER = "2026-12-19T11:00:00+00:00"


def als_bytes(**inhalt: Any) -> bytes:
    return json.dumps(inhalt).encode()


def meldung(datei: str, **anders: Any) -> bytes:
    return als_bytes(
        **(
            {
                "art": "liegen_geblieben",
                "pruefstand": "P1",
                "datei": datei,
                "groesse_byte": 10,
                "letzte_aenderung": ZEIT,
                "gemeldet_am": ZEIT,
            }
            | anders
        )
    )


def test_ein_unlesbares_lebenszeichen_verdeckt_die_anderen_nicht() -> None:
    zeichen = lies_lebenszeichen(
        {
            "lebenszeichen/P1.json": als_bytes(pruefstand="P1", zeit=ZEIT, wartet_auf_hochladen=2),
            "lebenszeichen/P2.json": b"{abgeschnitten",
            "lebenszeichen/P3.json": als_bytes(pruefstand="P3"),  # ohne Zeit
            "lebenszeichen/P4.json": als_bytes(zeit="2026-12-19T10:00:00"),  # ohne Zeitzone
            "lebenszeichen/P5.json": b"[]",
        }
    )

    assert zeichen["P1"] is not None
    assert zeichen["P1"].zeit == datetime(2026, 12, 19, 10, tzinfo=UTC)
    assert zeichen["P1"].wartet_auf_hochladen == 2
    assert [zeichen[p] for p in ("P2", "P3", "P4", "P5")] == [None] * 4


def test_offen_sind_nur_lesbare_meldungen_die_noch_niemand_erledigt_hat() -> None:
    offen = lies_liegen_gebliebene(
        {
            "meldungen/P1/a.tmp.json": meldung("a.tmp"),
            "meldungen/P1/b.tmp.json": meldung("b.tmp", erledigt=ZEIT),
            "meldungen/P1/c.tmp.json": b"nicht lesbar",
            "meldungen/P1/d.tmp.json": als_bytes(art="liegen_geblieben", datei="d.tmp"),
            "meldungen/P1/e.tmp.json": meldung("e.tmp", art="anderes"),
        },
        {},
    )

    assert [(g.datei, g.entscheid) for g in offen] == [("a.tmp", None)]


def test_ein_entscheid_gilt_nur_fuer_den_stand_der_datei_den_er_nennt() -> None:
    entscheid = {"entscheid": "verwerfen", "wer": "Paul", "zeit": SPAETER}
    entscheide = {
        "entscheide/P1/a.tmp.json": als_bytes(**entscheid, letzte_aenderung=ZEIT),
        "entscheide/P1/b.tmp.json": als_bytes(**entscheid, letzte_aenderung=SPAETER),
        "entscheide/P1/c.tmp.json": als_bytes(**entscheid),  # aus der Zeit davor
        "entscheide/P1/d.tmp.json": b"kaputt",
    }

    offen = lies_liegen_gebliebene(
        {f"meldungen/P1/{n}.tmp.json": meldung(f"{n}.tmp") for n in "abcd"}, entscheide
    )

    assert [(g.datei, g.entscheid, g.entschieden_von) for g in offen] == [
        ("a.tmp", "verwerfen", "Paul"),
        ("b.tmp", None, None),
        ("c.tmp", None, None),
        ("d.tmp", None, None),
    ]
