from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text

from pruefdaten_datenbank.migrieren import auf_stand, einstellung, nur_eigene_bereiche, zurueck
from pruefdaten_datenbank.modelle import BUCH, KENNWERTE, Basis


def bereiche(adresse: str) -> set[str]:
    motor = create_engine(adresse)
    with motor.connect() as verbindung:
        namen = verbindung.execute(text("SELECT schema_name FROM information_schema.schemata"))
        gefunden = {zeile[0] for zeile in namen} & {BUCH, KENNWERTE}
    motor.dispose()
    return gefunden


def test_jede_migration_laesst_sich_zuruecknehmen(leere_datenbank: str) -> None:
    schritte = list(ScriptDirectory.from_config(einstellung()).walk_revisions())
    staende = [schritt.revision for schritt in reversed(schritte)]
    assert staende == [
        "0001",
        "0002",
        "0003",
        "0004",
        "0005",
        "0006",
        "0007",
        "0008",
        "0009",
        "0010",
        "0011",
        "0012",
        "0013",
        "0014",
        "0015",
        "0016",
        "0017",
        "0018",
        "0019",
        "0020",
        "0021",
        "0022",
        "0023",
        "0024",
    ]

    vorher = "base"
    for stand in staende:
        auf_stand(leere_datenbank, stand)
        zurueck(leere_datenbank, vorher)
        auf_stand(leere_datenbank, stand)
        vorher = stand
    assert bereiche(leere_datenbank) == {BUCH, KENNWERTE}

    zurueck(leere_datenbank)
    assert bereiche(leere_datenbank) == set()


def test_modell_und_migrationen_ergeben_dasselbe_schema(datenbank: Engine) -> None:
    with datenbank.connect() as verbindung:
        vergleich = MigrationContext.configure(
            verbindung,
            opts={
                "include_schemas": True,
                "include_name": nur_eigene_bereiche,
                "compare_server_default": True,
            },
        )
        unterschiede = compare_metadata(vergleich, Basis.metadata)

    assert unterschiede == []


def test_datumsdimension_ist_lueckenlos(datenbank: Engine) -> None:
    with datenbank.connect() as verbindung:
        anzahl, erster, letzter = verbindung.execute(
            text("SELECT count(*), min(datum), max(datum) FROM kennwerte.dim_datum")
        ).one()
        neujahr = verbindung.execute(
            text(
                "SELECT datum_key, kalenderwoche, kw_jahr, wochentag "
                "FROM kennwerte.dim_datum WHERE datum = '2027-01-01'"
            )
        ).one()

    assert anzahl == (letzter - erster).days + 1
    # Der 1. Januar 2027 ist ein Freitag und gehört noch zur Kalenderwoche 53 von 2026
    assert tuple(neujahr) == (20270101, 53, 2026, 5)
