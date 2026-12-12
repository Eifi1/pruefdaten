"""Was nur über Paketgrenzen hinweg prüfbar ist."""

import pytest

from pruefdaten_plattform.regeln import NACH_NAME
from pruefdaten_simulation.schreiber import FORMEN


@pytest.mark.parametrize("programm", sorted(FORMEN))
def test_regeln_kennen_die_kanaele_des_simulierten_pruefstands(programm: str) -> None:
    form, regel = FORMEN[programm], NACH_NAME[programm]

    assert regel.gruppe == form.gruppe
    assert regel.kanaele == {kanal: signal for signal, kanal in form.kanaele.items()}
    for name, eigenschaft in regel.stammdaten.items():
        assert form.stammdaten[name.removesuffix("_id")] == eigenschaft
