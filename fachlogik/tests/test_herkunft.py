from importlib.resources import files

from pruefdaten_fachlogik.herkunft import DATEIEN, fingerabdruck, quelltext, stellen


def test_der_quelltext_umfasst_alles_was_rechnet() -> None:
    """Kommt eine Datei dazu, muss sie hier stehen, sonst fehlt sie in der Ablage."""
    vorhanden = {p.name for p in files("pruefdaten_fachlogik").iterdir() if p.name.endswith(".py")}

    assert vorhanden - set(DATEIEN) == {"__init__.py", "pruefdateien.py", "herkunft.py"}
    assert quelltext()["regelguete.py"].startswith('"""')


def test_jede_stelle_zeigt_auf_ihre_funktion_oder_konstante() -> None:
    dateien = quelltext()

    gefunden = {s.kennwert: s for s in stellen(dateien)}

    assert len(gefunden) == 12
    for s in gefunden.values():
        zeilen = dateien[s.datei].splitlines()[s.von - 1 : s.bis]
        assert zeilen[0].startswith((f"def {s.name}(", f"{s.name} ")), s
        assert s.von <= s.bis
    regel = gefunden["regelguete"]
    assert "return Regelguete(" in "\n".join(dateien["regelguete.py"].splitlines()[: regel.bis])


def test_der_fingerabdruck_zaehlt_nur_den_code() -> None:
    code = '"""Datei."""\n\n\ndef f(x):\n    """Tut etwas."""\n    return x + 1\n'
    umgeschrieben = "# Kommentar\ndef f(x):\n    return (\n        x + 1  # eins dazu\n    )\n"
    geaendert = "def f(x):\n    return x + 2\n"

    assert fingerabdruck({"a.py": code}) == fingerabdruck({"a.py": umgeschrieben})
    assert fingerabdruck({"a.py": code}) != fingerabdruck({"a.py": geaendert})
    assert fingerabdruck({"a.py": code}) != fingerabdruck({"b.py": code})  # der Name zählt


def test_eine_fehlende_stelle_faellt_weg() -> None:
    """Eine ältere Version kennt eine Funktion vielleicht noch nicht."""
    nur = {"spektrum.py": "def hauptfrequenz(x):\n    return 1\n"}

    assert [(s.kennwert, s.von, s.bis) for s in stellen(nur)] == [("hauptfrequenz", 1, 2)]
