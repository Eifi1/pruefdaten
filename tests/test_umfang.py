"""Die Schranke für grosse Dateien lässt nur weniger zu, nie mehr."""

import pytest
from infra.umfang import GRENZEN, miss, nachgefuehrt, pruefe

ZU_GROSS = GRENZEN["zeilen"] + 100


def umfang(zeilen: int, funktionen: int = 1) -> dict[str, int]:
    return {"zeilen": zeilen, "funktionen": funktionen}


def test_eine_neue_datei_muss_die_grenzen_einhalten() -> None:
    assert pruefe({"a.py": umfang(GRENZEN["zeilen"], GRENZEN["funktionen"])}, {}) == []
    assert "a.py" in pruefe({"a.py": umfang(ZU_GROSS)}, {})[0]
    assert "Funktionen" in pruefe({"a.py": umfang(1, GRENZEN["funktionen"] + 1)}, {})[0]


def test_eine_festgehaltene_datei_darf_nicht_wachsen() -> None:
    festgehalten = {"a.py": {"zeilen": ZU_GROSS}}

    assert pruefe({"a.py": umfang(ZU_GROSS)}, festgehalten) == []
    assert "bisher" in pruefe({"a.py": umfang(ZU_GROSS + 1)}, festgehalten)[0]


def test_wer_verkleinert_muss_nachfuehren() -> None:
    festgehalten = {"a.py": {"zeilen": ZU_GROSS}}

    assert "umfang-nachfuehren" in pruefe({"a.py": umfang(ZU_GROSS - 1)}, festgehalten)[0]


@pytest.mark.parametrize(
    ("zeilen", "danach"),
    [
        (ZU_GROSS + 50, {"a.py": {"zeilen": ZU_GROSS}}),  # gewachsen: bleibt beim alten Stand
        (ZU_GROSS - 50, {"a.py": {"zeilen": ZU_GROSS - 50}}),
        (GRENZEN["zeilen"], {}),  # unter der Grenze: braucht keinen Eintrag mehr
    ],
)
def test_nachfuehren_senkt_nur(zeilen: int, danach: dict[str, dict[str, int]]) -> None:
    ist = {"a.py": umfang(zeilen), "neu.py": umfang(ZU_GROSS)}

    assert nachgefuehrt(ist, {"a.py": {"zeilen": ZU_GROSS}}) == danach


def test_funktionen_werden_gezaehlt() -> None:
    python = "def a():\n    def b(): ...\n\nclass C:\n    async def d(self): ...\n"
    ts = (
        "export default function A() {}\nconst b = (x: number): string => '';\n"
        "const c = async () => {};\nconst d = 3;\nliste.map((x) => x);\n"
    )

    assert miss("a.py", python) == {"zeilen": 5, "funktionen": 3}
    assert miss("a.tsx", ts)["funktionen"] == 3
