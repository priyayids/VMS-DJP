from pathlib import Path

import pytest

from app.legacy.source import open_source

FIXTURE = Path(__file__).parents[1] / "fixtures" / "legacy_small.sql"


@pytest.fixture(scope="session")
def legacy_engine():
    """A throwaway MySQL 5.7 loaded with the synthetic legacy fixture (about 20 s on first use)."""
    with open_source(dump=FIXTURE) as engine:
        yield engine
