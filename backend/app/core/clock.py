"""Single source of "now" so tests can move time; business dates are always in the configured timezone."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().astimezone(ZoneInfo(get_settings().timezone)).date()


def start_of_day(d: date) -> datetime:
    """Midnight of `d` in the business timezone, as an aware datetime."""
    return datetime.combine(d, datetime.min.time(), ZoneInfo(get_settings().timezone))
