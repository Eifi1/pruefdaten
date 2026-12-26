"""Verbuchen und Abgleich gegen den echten Speicher und eine echte Datenbank."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import func, select, update
from umgebungstests.hilfen import Hochladen, ereignisse
from umgebungstests.hilfen import fassungen as alle_fassungen

from pruefdaten_datenbank.modelle import Datei, Ereignis, Fassung, Pruefstand
from pruefdaten_datenbank.verbindung import Sitzungen
from pruefdaten_plattform import schluessel_quittung
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import wartende
from pruefdaten_plattform.verbuchen import abgleich, stand, verbuche
from pruefdaten_plattform.zugriff import Zugriff

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

SCHLUESSEL = "rohdaten/P1/2026/03/04/P1-V001_0001.tdms"


def fassungen(sitzungen: Sitzungen) -> list[Fassung]:
    return alle_fassungen(sitzungen, SCHLUESSEL)


@pytest.fixture
def messdatei(tmp_path: Path) -> Path:
    """Verbuchen öffnet die Datei nicht. Irgendein Inhalt genügt."""
    pfad = tmp_path / "messdatei.tdms"
    pfad.write_bytes(b"erste Lieferung")
    return pfad


def test_neue_datei_wird_verbucht_und_quittiert(
    zugriff: Zugriff,
    s3: S3Client,
    bucket: str,
    lade_hoch: Hochladen,
    messdatei: Path,
) -> None:
    summe = lade_hoch(messdatei, SCHLUESSEL)

    ergebnis = verbuche(zugriff, SCHLUESSEL)

    assert ergebnis.neue_fassungen == [1]
    with zugriff.sitzungen() as sitzung:
        datei = sitzung.scalars(select(Datei)).one()
        assert (datei.schluessel, datei.status, datei.deleted) == (SCHLUESSEL, "eingegangen", False)
        assert sitzung.get_one(Pruefstand, datei.pruefstand_id).name == "P1"
    (fassung,) = fassungen(zugriff.sitzungen)
    assert (fassung.nummer, fassung.sha256, fassung.groesse_byte) == (1, summe, 15)
    assert ereignisse(zugriff.sitzungen) == [(None, "eingegangen", "Fassung 1 eingegangen")]
    quittung = json.loads(
        s3.get_object(Bucket=bucket, Key=schluessel_quittung(SCHLUESSEL, summe))["Body"].read()
    )
    assert (quittung["schluessel"], quittung["sha256"], quittung["fassung"]) == (
        SCHLUESSEL,
        summe,
        1,
    )


def test_dieselbe_meldung_noch_einmal_aendert_nichts(
    zugriff: Zugriff,
    s3: S3Client,
    bucket: str,
    lade_hoch: Hochladen,
    messdatei: Path,
) -> None:
    summe = lade_hoch(messdatei, SCHLUESSEL)
    verbuche(zugriff, SCHLUESSEL)

    noch_einmal = verbuche(zugriff, SCHLUESSEL)

    assert not noch_einmal.geaendert
    assert len(fassungen(zugriff.sitzungen)) == 1
    assert len(ereignisse(zugriff.sitzungen)) == 1
    quittungen = s3.list_object_versions(
        Bucket=bucket, Prefix=schluessel_quittung(SCHLUESSEL, summe)
    )
    assert len(quittungen["Versions"]) == 1  # auch die Quittung wurde nicht noch einmal geschrieben


def test_meldung_ohne_objekt_verbucht_nichts(zugriff: Zugriff) -> None:
    """Eine erfundene Meldung bringt nichts in die Buchführung."""
    ergebnis = verbuche(zugriff, "rohdaten/P1/2026/03/04/gibt_es_nicht.tdms")

    assert ergebnis.datei_id is None
    assert stand(zugriff.sitzungen) == {"mit Löschvermerk": 0}


def test_nachlieferung_wird_die_naechste_fassung(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    erste = lade_hoch(messdatei, SCHLUESSEL)
    verbuche(zugriff, SCHLUESSEL)
    messdatei.write_bytes(b"zweite Lieferung mit anderem Inhalt")
    zweite = lade_hoch(messdatei, SCHLUESSEL)

    ergebnis = verbuche(zugriff, SCHLUESSEL)

    assert ergebnis.neue_fassungen == [2]
    assert [(f.nummer, f.sha256) for f in fassungen(zugriff.sitzungen)] == [(1, erste), (2, zweite)]
    assert ereignisse(zugriff.sitzungen)[-1] == (
        "eingegangen",
        "eingegangen",
        "Nachlieferung: Fassung 2 ersetzt Fassung 1",
    )
    assert zugriff.speicher.schluessel("quittung/") == {
        schluessel_quittung(SCHLUESSEL, erste),
        schluessel_quittung(SCHLUESSEL, zweite),
    }


def test_zwei_fassungen_auf_einmal_behalten_die_reihenfolge_des_speichers(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    """Die Meldung zur ersten Fassung ging verloren, die zur zweiten kommt an."""
    erste = lade_hoch(messdatei, SCHLUESSEL)
    messdatei.write_bytes(b"zweite Lieferung")
    zweite = lade_hoch(messdatei, SCHLUESSEL)

    ergebnis = verbuche(zugriff, SCHLUESSEL)

    assert ergebnis.neue_fassungen == [1, 2]
    assert [(f.nummer, f.sha256) for f in fassungen(zugriff.sitzungen)] == [(1, erste), (2, zweite)]


def test_ohne_pruefsumme_abgelegt_rechnet_die_plattform_selbst(
    zugriff: Zugriff, s3: S3Client, bucket: str
) -> None:
    """Etwa eine Datei, die jemand von Hand in den Speicher gelegt hat."""
    s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"von Hand abgelegt")

    verbuche(zugriff, SCHLUESSEL)

    assert (
        fassungen(zugriff.sitzungen)[0].sha256 == hashlib.sha256(b"von Hand abgelegt").hexdigest()
    )


def test_schluessel_ohne_pruefstand_wird_trotzdem_verbucht(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    """Was unter rohdaten/ liegt, steht in der Buchführung. Die Auswertung stellt es zurück."""
    lade_hoch(messdatei, "rohdaten/irgendwo/datei.tdms")

    verbuche(zugriff, "rohdaten/irgendwo/datei.tdms")

    with zugriff.sitzungen() as sitzung:
        datei = sitzung.scalars(select(Datei)).one()
        assert sitzung.get_one(Pruefstand, datei.pruefstand_id).name == "unbekannt"


class OhneQuittung(S3Speicher):
    """Ein Speicher, der gerade nichts annimmt."""

    def schreibe(self, schluessel: str, inhalt: bytes) -> None:
        raise ConnectionError("Speicher nicht erreichbar")


def test_gescheiterte_quittung_wird_nachgeholt(
    zugriff: Zugriff,
    speicher: S3Speicher,
    bucket: str,
    lade_hoch: Hochladen,
    messdatei: Path,
) -> None:
    summe = lade_hoch(messdatei, SCHLUESSEL)
    gestoert = OhneQuittung(
        speicher.s3.meta.endpoint_url, bucket, "pruefdaten", "nur-lokal-nur-lokal"
    )
    gestoert.s3 = speicher.s3

    with pytest.raises(ConnectionError):
        verbuche(Zugriff(zugriff.sitzungen, gestoert), SCHLUESSEL)

    assert len(fassungen(zugriff.sitzungen)) == 1  # verbucht ist die Datei trotzdem
    assert zugriff.speicher.schluessel("quittung/") == set()  # der Messrechner löscht noch nicht

    bericht = abgleich(zugriff)

    assert bericht.nachquittiert == [SCHLUESSEL]
    assert zugriff.speicher.schluessel("quittung/") == {schluessel_quittung(SCHLUESSEL, summe)}


# --- Abgleich ----------------------------------------------------------------------------


def test_abgleich_verbucht_was_keine_meldung_hatte(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    zweiter = "rohdaten/P2/2026/03/04/P2-V001_0001.tdms"
    lade_hoch(messdatei, SCHLUESSEL)
    lade_hoch(messdatei, zweiter)
    verbuche(zugriff, SCHLUESSEL)

    bericht = abgleich(zugriff)

    assert bericht.nachverbucht == [zweiter]
    assert stand(zugriff.sitzungen) == {"eingegangen": 2, "mit Löschvermerk": 0}
    assert ereignisse(zugriff.sitzungen)[-1] == (None, "eingegangen", "Fassung 1 eingegangen")

    nochmal = abgleich(zugriff)

    assert (nochmal.nachverbucht, nochmal.nachquittiert, nochmal.fehlt_im_speicher) == ([], [], [])
    with zugriff.sitzungen() as sitzung:
        assert sitzung.scalars(select(func.count()).select_from(Ereignis)).one() == 2


def test_abgleich_bleibt_beim_vorsatz(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    lade_hoch(messdatei, SCHLUESSEL)
    lade_hoch(messdatei, "rohdaten/P2/2026/03/04/P2-V001_0001.tdms")

    bericht = abgleich(zugriff, vorsatz="rohdaten/P1/")

    assert bericht.nachverbucht == [SCHLUESSEL]


def test_abgleich_setzt_den_loeschvermerk_und_nimmt_ihn_zurueck(
    zugriff: Zugriff,
    s3: S3Client,
    bucket: str,
    lade_hoch: Hochladen,
    messdatei: Path,
) -> None:
    lade_hoch(messdatei, SCHLUESSEL)
    verbuche(zugriff, SCHLUESSEL)

    vermerk = s3.delete_object(Bucket=bucket, Key=SCHLUESSEL)["VersionId"]
    bericht = abgleich(zugriff)

    assert bericht.fehlt_im_speicher == [SCHLUESSEL]
    with zugriff.sitzungen() as sitzung:
        datei = sitzung.scalars(select(Datei)).one()
        assert datei.deleted
        assert datei.deleted_at is not None
        assert datei.status == "eingegangen"  # der Status bleibt, der Vermerk kommt dazu
    assert ereignisse(zugriff.sitzungen)[-1] == ("eingegangen", "eingegangen", "Fehlt im Speicher")
    assert stand(zugriff.sitzungen) == {"mit Löschvermerk": 1}
    assert abgleich(zugriff).fehlt_im_speicher == []  # nur einmal gemeldet

    s3.delete_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=vermerk)  # Löschen rückgängig
    bericht = abgleich(zugriff)

    assert bericht.wieder_da == [SCHLUESSEL]
    with zugriff.sitzungen() as sitzung:
        datei = sitzung.scalars(select(Datei)).one()
        assert (datei.deleted, datei.deleted_at) == (False, None)
    assert len(fassungen(zugriff.sitzungen)) == 1


def test_abgleich_bemerkt_eine_endgueltig_entfernte_datei(
    zugriff: Zugriff,
    s3: S3Client,
    bucket: str,
    lade_hoch: Hochladen,
    messdatei: Path,
) -> None:
    lade_hoch(messdatei, SCHLUESSEL)
    verbuche(zugriff, SCHLUESSEL)
    kennung = fassungen(zugriff.sitzungen)[0].speicher_fassung

    s3.delete_object(Bucket=bucket, Key=SCHLUESSEL, VersionId=kennung)
    bericht = abgleich(zugriff)

    assert bericht.fehlt_im_speicher == [SCHLUESSEL]
    assert len(fassungen(zugriff.sitzungen)) == 1  # dass es die Datei gab, bleibt sichtbar


def test_eine_nachlieferung_wartet_nicht_auf_den_fehler_ihrer_vorgaengerin(
    zugriff: Zugriff, s3: S3Client, bucket: str
) -> None:
    s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"eins")
    verbuche(zugriff, SCHLUESSEL)
    with zugriff.sitzungen.begin() as sitzung:
        sitzung.execute(update(Datei).values(fehler="Speicher weg", fehlversuche=4))
    assert wartende(zugriff.sitzungen, ohne_fehlgeschlagene=True) == []

    s3.put_object(Bucket=bucket, Key=SCHLUESSEL, Body=b"zwei")
    verbuche(zugriff, SCHLUESSEL)

    (w,) = wartende(zugriff.sitzungen, ohne_fehlgeschlagene=True)
    assert (w.schluessel, w.fassung) == (SCHLUESSEL, 2)


def test_wann_quittiert_wurde_steht_in_der_buchfuehrung(
    zugriff: Zugriff, lade_hoch: Hochladen, messdatei: Path
) -> None:
    """Bei Quittungen aus der Zeit vor dieser Spalte sagt es die Quittung selbst."""
    lade_hoch(messdatei, SCHLUESSEL)
    damals = datetime(2026, 3, 4, 9, tzinfo=UTC)
    verbuche(zugriff, SCHLUESSEL, jetzt=damals)
    assert fassungen(zugriff.sitzungen)[0].quittiert_am == damals

    with zugriff.sitzungen.begin() as sitzung:
        sitzung.execute(update(Fassung).values(quittiert_am=None))
    bericht = abgleich(zugriff)

    assert fassungen(zugriff.sitzungen)[0].quittiert_am == damals
    assert bericht.nachquittiert == []  # geschrieben hat er keine
