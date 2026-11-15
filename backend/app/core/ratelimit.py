"""Request limits kept in Postgres: shared by every API worker (production runs 2) and kept across restarts.

Each hit is one atomic upsert on its own connection, so it counts even when the request itself then fails.
shortcut: fixed windows, so a burst at a window boundary can reach twice the limit; fine for brute-force and
scraping protection, use a sliding window if exact limits ever matter.
"""

import random
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.core.db import Base, get_engine


class RateLimit(Base):
    """One counter per key and window; written with plain SQL below (one atomic upsert per hit)."""

    __tablename__ = "rate_limit"
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer)


_UPSERT = text(
    "INSERT INTO rate_limit (key, window_start, hits) VALUES (:k, to_timestamp(:w), 1) "
    "ON CONFLICT (key, window_start) DO UPDATE SET hits = rate_limit.hits + 1 RETURNING hits"
)


def _window(window_s: int) -> tuple[int, int]:
    now = int(clock.now().timestamp())
    start = now - now % window_s
    return start, start + window_s - now  # window start, seconds until it ends


def count(key: str, window_s: int) -> int:
    start, _ = _window(window_s)
    with get_engine().connect() as c:
        n = c.execute(
            text("SELECT hits FROM rate_limit WHERE key = :k AND window_start = to_timestamp(:w)"),
            {"k": key, "w": start},
        ).scalar()
    return n or 0


def add(key: str, window_s: int) -> int:
    """Counts one event for `key` in the current window; returns the count so far."""
    start, _ = _window(window_s)
    with get_engine().begin() as c:
        n = c.execute(_UPSERT, {"k": key, "w": start}).scalar_one()
        if random.random() < 0.01:  # housekeeping now and then; windows are at most a day long
            c.execute(text("DELETE FROM rate_limit WHERE window_start < now() - interval '2 days'"))
    return n


def hit(key: str, limit: int, window_s: int, code: str = "rate_limited") -> None:
    """Counts one request for `key`; 429 with Retry-After once more than `limit` arrive in the window."""
    if add(key, window_s) > limit:
        raise HTTPException(429, code, headers={"Retry-After": str(_window(window_s)[1])})


def reset(key: str) -> None:
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM rate_limit WHERE key = :k"), {"k": key})


def blocked(key: str, limit: int, window_s: int, code: str) -> None:
    """429 when `key` already used up its window, without counting this request (e.g. failed logins only)."""
    if count(key, window_s) >= limit:
        raise HTTPException(429, code, headers={"Retry-After": str(_window(window_s)[1])})
