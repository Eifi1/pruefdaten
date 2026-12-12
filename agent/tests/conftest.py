from collections.abc import Iterator
from pathlib import Path

import pytest

from messrechner import Messrechner


@pytest.fixture
def rechner(tmp_path: Path) -> Iterator[Messrechner]:
    rechner = Messrechner(tmp_path)
    yield rechner
    rechner.journal.schliesse()
