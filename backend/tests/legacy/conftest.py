from pathlib import Path

import pytest

from app.legacy.source import open_source

FIXTURE = Path(__file__).parents[1] / "fixtures" / "legacy_small.sql"


@pytest.fixture(scope="session")
def legacy_engine():
    """A throwaway MySQL 5.7 loaded with the synthetic legacy fixture (about 20 s on first use)."""
    with open_source(dump=FIXTURE) as engine:
        yield engine


@pytest.fixture(autouse=True)
def cutover_day(monkeypatch):
    """The fixture's 'today' at cutover: visits on 2026-10-22 are current, older ones are history."""
    from datetime import date

    from app.core import clock

    monkeypatch.setattr(clock, "today", lambda: date(2026, 10, 22))
